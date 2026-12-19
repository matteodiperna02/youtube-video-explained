"""Use case "analyze a video from the web" (Phase 6): the analysis runs in the background.

A new analysis takes from 10 seconds to about a minute, so the API does not keep the
request open (docs/architecture.md, section 2.2):

1. `submit` checks the URL, then the cache: a cached report goes straight to the
   user's history, with no job and no cost. Otherwise it returns the user's job
   already active for the same video and language, or creates a new one after the
   daily limit check (RNF-7).
2. `run` executes the job in a worker thread, with the same `analyze` service as the
   CLI; the browser polls the job status.

Two users asking for the same new video at the same time get one job each, but the
jobs for a (video, language) pair run one at a time: the second finds the report of
the first in the cache, so the video is processed once. The locks are in-process:
the web server runs as one process (Phase 9 may move jobs to a real queue).

The progress of a running job (TODO item 4: the stage of the flow, the chunks done)
is kept in memory too, for the job page: after a restart the job fails anyway
(`recover`), so nothing is lost by not saving it.
"""

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from app import APP_VERSION
from app.config import Settings
from app.core.errors import AnalysisError
from app.core.progress import Progress
from app.core.prompts import PROMPT_VERSION
from app.db.models import AnalysisJob, utcnow
from app.services import llm_log
from app.services.analysis import analyze
from app.services.backend import Backend
from app.utils.youtube import parse_video_url

logger = logging.getLogger(__name__)

KEPT_PROGRESS = 200  # progress of the last jobs kept in memory (a failed job shows its stage)


@dataclass
class Submission:
    youtube_id: str
    language: str
    job: AnalysisJob | None = None  # None when the report came from the cache
    created: bool = False  # a new job: the caller must start `run(job.id)`
    report_id: int | None = None  # set when the report came from the cache
    report: dict | None = None


class JobService:
    def __init__(self, settings: Settings, backend: Backend, analyze_fn: Callable = analyze):
        if backend.jobs is None or backend.history_store is None:
            raise ValueError("Background analyses need the MySQL backend (DATABASE_URL).")
        self.settings = settings
        self.backend = backend
        self.jobs = backend.jobs
        self.analyze = analyze_fn
        self._slots = threading.BoundedSemaphore(max(1, settings.max_concurrent_jobs))
        self._key_locks: dict[tuple[str, str], threading.Lock] = {}
        self._key_locks_guard = threading.Lock()
        self._progress: OrderedDict[str, Progress] = OrderedDict()
        self._progress_guard = threading.Lock()

    # --- Request side -----------------------------------------------------------

    def submit(self, user_id: int, url: str, language: str) -> Submission:
        """Raises AnalysisError: `invalid_url`, `unsupported_url` or `daily_limit`."""
        youtube_id = parse_video_url(url)  # no network: rejects bad links before any job

        t0 = time.perf_counter()
        cached = self.backend.report_store.get(youtube_id, language, PROMPT_VERSION)
        if cached is not None:
            self.backend.history_store.add(user_id, cached.id)
            self._log_cached(user_id, youtube_id, language, cached.id, cached.report, t0)
            return Submission(youtube_id, language, report_id=int(cached.id), report=cached.report)

        active = self.jobs.find_active(user_id, youtube_id, language)
        if active is not None:  # the same request sent twice (double click, two tabs)
            return Submission(youtube_id, language, job=active)

        limit = self.settings.daily_analysis_limit
        if self.remaining_today(user_id) <= 0:
            raise AnalysisError("daily_limit", limit=limit)

        job = self.jobs.create(user_id, youtube_id, language)
        logger.info("Job %s created: %s (%s) for user %s", job.id, youtube_id, language, user_id)
        return Submission(youtube_id, language, job=job, created=True)

    def _log_cached(self, user_id, youtube_id, language, report_id, report, t0) -> None:
        """A report served from the cache never reaches `analyze`: its run is written
        here (0 LLM calls), so the analysis log counts it too (TODO items 1 and 5)."""
        llm_log.record_run(
            self.backend.llm_log,
            llm_log.RunStart(
                source="web",
                language=language,
                model=self.settings.llm_model,
                reasoning_effort=self.settings.llm_reasoning_effort,
                prompt_version=PROMPT_VERSION,
                app_version=APP_VERSION,
                user_id=user_id,
                youtube_id=youtube_id,
            ),
            "cached",
            duration_ms=round((time.perf_counter() - t0) * 1000),
            report_id=str(report_id),
            video_title=report["video"].get("title"),
            video_duration_seconds=report["video"].get("duration_seconds"),
        )

    def remaining_today(self, user_id: int) -> int:
        """New analyses the user can still start in the next 24 hours (RNF-7)."""
        used = self.jobs.count_since(user_id, utcnow() - timedelta(hours=24))
        return max(0, self.settings.daily_analysis_limit - used)

    def get(self, job_id: str, user_id: int) -> tuple[AnalysisJob, dict | None] | None:
        """The user's job and, once done, its report (None if removed from the history)."""
        job = self.jobs.get(job_id, user_id)
        if job is None:
            return None
        report = None
        if job.status == "done" and job.report_id is not None:
            report = self.backend.history.get_report(user_id, job.report_id)
        return job, report

    def progress(self, job_id: str) -> dict | None:
        """Stages reached by the job so far; None if it has not started (or the server
        restarted since)."""
        with self._progress_guard:
            tracker = self._progress.get(job_id)
        return tracker.snapshot() if tracker else None

    def _new_progress(self, job_id: str) -> Progress:
        tracker = Progress()
        with self._progress_guard:
            self._progress[job_id] = tracker
            while len(self._progress) > KEPT_PROGRESS:
                self._progress.popitem(last=False)
        return tracker

    # --- Worker side ------------------------------------------------------------

    def run(self, job_id: str) -> None:
        """Runs a queued job to the end. Never raises: the outcome goes in the job row."""
        job = self.jobs.get(job_id)
        if job is None or job.status != "queued":
            return
        with self._slots, self._key_lock(job.youtube_id, job.language):
            self.jobs.set_running(job_id)
            tracker = self._new_progress(job_id)
            try:
                result = self.analyze(
                    job.youtube_id,
                    language=job.language,
                    fmt="json",
                    user_id=job.user_id,
                    settings=self.settings,
                    backend=self.backend,
                    source="web",
                    job_id=job_id,
                    progress=tracker,
                )
            except AnalysisError as e:
                logger.info("Job %s failed: %s (%s)", job_id, e.code, e.detail)
                self.jobs.set_error(job_id, e.code)
            except Exception:
                logger.exception("Job %s failed with an unexpected error", job_id)
                self.jobs.set_error(job_id, "internal_error")
            else:
                self.jobs.set_done(job_id, int(result.report_id))
                logger.info("Job %s done: report %s", job_id, result.report_id)

    def error_message(self, code: str, language: str) -> str:
        """User-facing message of a job's error code, in the language of the analysis."""
        try:
            error = AnalysisError(code, max_hours=self.settings.max_video_seconds // 3600)
        except ValueError:  # a code written by a newer version of the app
            return code
        return error.message(language)

    def recover(self) -> int:
        """At startup: jobs of a previous server process cannot finish any more."""
        return self.jobs.fail_unfinished("job_interrupted")

    def _key_lock(self, youtube_id: str, language: str) -> threading.Lock:
        with self._key_locks_guard:
            return self._key_locks.setdefault((youtube_id, language), threading.Lock())
