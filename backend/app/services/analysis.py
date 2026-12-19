"""Use case "analyze a video": shared by the CLI and the web worker (app/services/jobs.py).

Every call is one run in the analysis log (app/services/llm_log.py): opened before
the flow, closed with `done`, `cached` or `error` after it.
"""

import asyncio
from dataclasses import dataclass

from app import APP_VERSION
from app.config import Settings
from app.core.errors import AnalysisError
from app.core.flow import create_flow
from app.core.progress import Progress
from app.core.prompts import PROMPT_VERSION
from app.db.stores import HistoryStore, ReportStore, TranscriptStore
from app.services import llm_log
from app.services.backend import Backend, open_backend
from app.utils.youtube import parse_video_url


@dataclass
class AnalysisResult:
    output: str | bytes  # rendered report: md, html or json text; pdf bytes
    report: dict  # canonical JSON report
    report_id: str  # database id (MySQL) or file key
    from_cache: bool
    in_history: bool = False  # added to the user's history


async def analyze_async(
    url: str,
    language: str = "it",
    fmt: str = "md",
    *,
    user_id: int | None = None,
    settings: Settings | None = None,
    backend: Backend | None = None,
    report_store: ReportStore | None = None,
    transcript_store: TranscriptStore | None = None,
    history_store: HistoryStore | None = None,
    log: llm_log.LlmLog | None = None,
    source: str = "cli",
    job_id: str | None = None,
    progress: Progress | None = None,
    retry_wait: float = 5,
) -> AnalysisResult:
    """Run the flow. Raises AnalysisError with a user-facing message on failure.

    Stores given one by one (tests) win over `backend`; without either, the
    backend is chosen from the settings (MySQL if DATABASE_URL is set). The
    analysis log is `log`, or the backend's one. `progress`, if given, follows the
    stages of the flow (the web job page shows them).
    """
    settings = settings or Settings.from_env()
    if report_store is None or transcript_store is None:
        backend = backend or open_backend(settings)
        report_store = report_store or backend.report_store
        transcript_store = transcript_store or backend.transcript_store
        history_store = history_store or backend.history_store
    if log is None and backend is not None:
        log = backend.llm_log
    flow = create_flow(
        report_store=report_store,
        transcript_store=transcript_store,
        history_store=history_store,
        model=settings.llm_model,
        max_video_seconds=settings.max_video_seconds,
        chunk_max_tokens=settings.chunk_max_tokens,
        chunk_overlap_seconds=settings.chunk_overlap_seconds,
        map_concurrency=settings.map_concurrency,
        retry_wait=retry_wait,
    )
    shared = {
        "request": {"url": url, "language": language, "format": fmt, "user_id": user_id},
        "progress": progress,
    }
    run = llm_log.start_run(
        log,
        llm_log.RunStart(
            source=source,
            language=language,
            model=settings.llm_model,
            reasoning_effort=settings.llm_reasoning_effort,
            prompt_version=PROMPT_VERSION,
            app_version=APP_VERSION,
            user_id=user_id,
            job_id=job_id,
            youtube_id=_video_id(url),
        ),
    )
    with llm_log.run_scope(run):
        try:
            await flow.run_async(shared)
        except AnalysisError as e:
            llm_log.finish_run(
                run, "error", error_code=e.code, error_detail=e.detail, **_run_info(shared)
            )
            raise
        except BaseException as e:  # also cancellation: the run must not stay "running"
            llm_log.finish_run(
                run,
                "error",
                error_code="internal_error",
                error_detail=repr(e),
                **_run_info(shared),
            )
            raise
        llm_log.finish_run(
            run,
            "cached" if shared["from_cache"] else "done",
            report_id=str(shared["report_id"]),
            **_run_info(shared),
        )
    return AnalysisResult(
        output=shared["output"],
        report=shared["report"],
        report_id=shared["report_id"],
        from_cache=shared["from_cache"],
        in_history=shared.get("in_history", False),
    )


def _video_id(url: str) -> str | None:
    """The video id at the start of the run (no network): it names the log file."""
    try:
        return parse_video_url(url)
    except AnalysisError:
        return None  # ValidateURL reports the error


def _run_info(shared: dict) -> dict:
    """What the flow learned about the video, for the run record (also after an error)."""
    video = shared.get("video")
    if video is None and "report" in shared:  # from the cache: no metadata request
        video = shared["report"]["video"]
    if video is not None and not isinstance(video, dict):
        video = video.model_dump()
    chunks = shared.get("chunks")
    return {
        "youtube_id": shared.get("video_id"),
        "video_title": video["title"] if video else None,
        "video_duration_seconds": video.get("duration_seconds") if video else None,
        "path": None if not chunks else ("single" if len(chunks) == 1 else "map_reduce"),
        "chunks": len(chunks) if chunks else None,
    }


def analyze(url: str, language: str = "it", fmt: str = "md", **kwargs) -> AnalysisResult:
    """Sync wrapper for the CLI and the web worker thread."""
    return asyncio.run(analyze_async(url, language, fmt, **kwargs))
