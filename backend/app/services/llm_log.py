"""Log of every analysis and every LLM call (TODO item 1, docs/plan_files/PLAN-1-llm-log.md).

Two levels:
- a **run**: one request to analyze a video (CLI or web), cache hits included;
- its **calls**: every request sent to the model, retries and rejected answers
  included, with system prompt, user prompt and full response.

`analyze_async` opens a run and puts it in a context variable; `app/utils/call_llm.py`
reads it, so no node has to pass the run around. Asyncio tasks (parallel Map step)
copy the context, and a worker thread runs its own `asyncio.run`, so every call
finds its run.

Logging is best effort: the helpers of this module catch every error of the log
and only write a warning, so a broken log never stops an analysis.

Implementations:
- `SqlLlmLog` (app/db/repositories.py): MySQL, for queries, analytics and `main.py logs`;
- `MarkdownLlmLog` (below): one Markdown file per analysis in the backend's `logs/`
  folder (LOGS_DIR), rewritten at every event, so it can be read while it runs;
- `CompositeLlmLog`: both at once (each one best effort on its own).
`None` means "no log".
"""

import logging
import re
import threading
import time
import unicodedata
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Protocol

from app.db.models import utcnow

logger = logging.getLogger(__name__)


# --- Records ------------------------------------------------------------------


@dataclass
class RunStart:
    source: str  # cli | web
    language: str
    model: str
    reasoning_effort: str | None
    prompt_version: str
    app_version: str
    user_id: int | None = None
    job_id: str | None = None
    youtube_id: str | None = None
    started_at: datetime = field(default_factory=utcnow)


@dataclass
class RunOutcome:
    status: str  # done | cached | error
    finished_at: datetime
    duration_ms: int
    error_code: str | None = None
    error_detail: str | None = None
    report_id: str | None = None  # database id as text, or the file store key
    youtube_id: str | None = None
    video_title: str | None = None
    video_duration_seconds: int | None = None
    path: str | None = None  # single | map_reduce
    chunks: int | None = None


@dataclass
class CallRecord:
    run_id: str | None
    seq: int
    step: str
    chunk_index: int | None
    attempt: int
    model: str
    response_model: str | None
    reasoning_effort: str | None
    max_output_tokens: int
    output_schema: str | None
    status: str  # ok | rejected | incomplete | refused | api_error
    error: str | None
    response_id: str | None
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float | None
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    system_prompt: str | None
    user_prompt: str
    response_text: str | None


CallId = int | str | tuple  # database id, "<run_id>#<seq>" (Markdown), tuple (composite)


class LlmLog(Protocol):
    def start_run(self, run_id: str, start: RunStart) -> None: ...
    def finish_run(self, run_id: str, outcome: RunOutcome) -> None: ...
    def record_call(self, call: CallRecord) -> CallId | None: ...
    def mark_rejected(self, call_id: CallId, reason: str) -> None: ...
    def purge_payloads(self, older_than: datetime) -> int: ...
    # Reading, for `python main.py logs` (dicts with the column names).
    def list_runs(
        self, limit: int = 20, status: str | None = None, youtube_id: str | None = None
    ) -> list[dict]: ...
    def get_run(self, run_id: str) -> tuple[dict, list[dict]] | None: ...


# --- The current run ------------------------------------------------------------


@dataclass
class RunContext:
    run_id: str
    log: LlmLog
    t0: float = field(default_factory=time.perf_counter)
    _seq: int = 0
    _attempts: dict = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def next_call(self, step: str, chunk_index: int | None) -> tuple[int, int]:
        """(seq, attempt) of a new call. The Map tasks run concurrently: hence the lock."""
        with self._lock:
            self._seq += 1
            key = (step, chunk_index)
            self._attempts[key] = self._attempts.get(key, 0) + 1
            return self._seq, self._attempts[key]

    def elapsed_ms(self) -> int:
        return round((time.perf_counter() - self.t0) * 1000)


_current_run: ContextVar[RunContext | None] = ContextVar("llm_run", default=None)
# Log for calls made outside a run (manual tests of call_llm.py).
_standalone_log: ContextVar[LlmLog | None] = ContextVar("llm_standalone_log", default=None)


def current_run() -> RunContext | None:
    return _current_run.get()


def start_run(log: LlmLog | None, start: RunStart) -> RunContext | None:
    """Writes the run as `running` and makes it current. None when there is no log."""
    if log is None:
        return None
    run = RunContext(run_id=str(uuid.uuid4()), log=log)
    _safe("start the run", log.start_run, run.run_id, start)
    return run


@contextmanager
def run_scope(run: RunContext | None) -> Iterator[RunContext | None]:
    """Makes `run` the current run inside the block."""
    token = _current_run.set(run)
    try:
        yield run
    finally:
        _current_run.reset(token)


def note_video(title: str | None) -> None:
    """The flow knows the video title (metadata): the Markdown file takes its name."""
    run = _current_run.get()
    if run is not None and hasattr(run.log, "note_video"):
        _safe("note the video", run.log.note_video, run.run_id, title)


def finish_run(run: RunContext | None, status: str, **outcome) -> None:
    if run is None:
        return
    outcome.setdefault("duration_ms", run.elapsed_ms())
    result = RunOutcome(status=status, finished_at=utcnow(), **outcome)
    _safe("finish the run", run.log.finish_run, run.run_id, result)


def record_run(log: LlmLog | None, start: RunStart, status: str, **outcome) -> None:
    """A run with no LLM call, written at once (web reports served from the cache)."""
    run = start_run(log, start)
    finish_run(run, status, **outcome)


@contextmanager
def standalone_log(log: LlmLog | None) -> Iterator[None]:
    """Logs the calls made inside the block that do not belong to a run."""
    token = _standalone_log.set(log)
    try:
        yield
    finally:
        _standalone_log.reset(token)


def record_call(*, step: str, chunk_index: int | None, **fields) -> CallId | None:
    """Called by app/utils/call_llm.py for every request; returns the call id."""
    run = _current_run.get()
    if run is not None:
        log, run_id = run.log, run.run_id
        seq, attempt = run.next_call(step, chunk_index)
    else:
        log, run_id, seq, attempt = _standalone_log.get(), None, 1, 1
    if log is None:
        return None
    call = CallRecord(
        run_id=run_id, seq=seq, step=step, chunk_index=chunk_index, attempt=attempt, **fields
    )
    return _safe("record the call", log.record_call, call)


def mark_rejected(call_id: CallId | None, reason: str) -> None:
    """The model answered, but our validation refused the answer (it will be retried)."""
    run = _current_run.get()
    log = run.log if run is not None else _standalone_log.get()
    if log is None or call_id is None:
        return
    _safe("mark the call as rejected", log.mark_rejected, call_id, reason)


def purge_payloads(log: LlmLog | None, older_than: datetime) -> int:
    """Deletes prompts and responses older than `older_than`; the numbers stay."""
    if log is None:
        return 0
    return _safe("delete old prompts and responses", log.purge_payloads, older_than) or 0


def _safe(what: str, fn, *args):
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 (the log must never break an analysis)
        logger.warning("LLM log: could not %s (%r)", what, exc)
        return None


class RunIdFilter(logging.Filter):
    """Adds `run` to log records (" [run 1a2b3c4d]" or ""), for the log format."""

    def filter(self, record: logging.LogRecord) -> bool:
        run = _current_run.get()
        record.run = f" [run {run.run_id[:8]}]" if run is not None else ""
        return True


# --- Markdown files ----------------------------------------------------------------

PAYLOAD_KEYS = ("system_prompt", "user_prompt", "response_text")
MAX_RUNS_IN_MEMORY = 50


def _fence(text: str, lang: str = "text") -> str:
    """A code block whose fence is longer than any run of backticks in the text."""
    longest, current = 0, 0
    for ch in text:
        current = current + 1 if ch == "`" else 0
        longest = max(longest, current)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{lang}\n{text}\n{fence}"


def _when(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S UTC") if value else "-"


def _secs(ms: int | None) -> str:
    return "-" if ms is None else f"{ms / 1000:.1f} s"


def _usd(value: float | None) -> str:
    return "unknown" if value is None else f"${value:.6f}"


def _length(seconds: int | None) -> str:
    if not seconds:
        return "-"
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _cell(value) -> str:
    return str(value if value not in (None, "") else "-").replace("|", "\\|").replace("\n", " ")


@dataclass
class _MdRun:
    run_id: str
    start: RunStart
    path: Path | None = None  # chosen at the first write, renamed when the title arrives
    title: str | None = None  # from the metadata, before the end of the run
    outcome: RunOutcome | None = None
    calls: list[CallRecord] = field(default_factory=list)

    @property
    def video_title(self) -> str | None:
        return (self.outcome.video_title if self.outcome else None) or self.title

    @property
    def youtube_id(self) -> str | None:
        return (self.outcome.youtube_id if self.outcome else None) or self.start.youtube_id


# Day folders sort newest first by name, in any file manager: the prefix is the number
# of days left until this date, so it gets smaller every day (26677_2026-12-17,
# 26676_2026-12-18, ...).
_COUNTDOWN_TO = date(2100, 1, 1)


def day_folder(day: date) -> str:
    return f"{(_COUNTDOWN_TO - day).days:05d}_{day:%Y-%m-%d}"


def _local(value: datetime) -> datetime:
    """A UTC time of the database (naive) in the time zone of this machine."""
    return value.replace(tzinfo=UTC).astimezone()


def file_slug(text: str, max_length: int = 80) -> str:
    """A video title as a file name: letters and digits (accents kept), every other
    run of characters becomes one "-"; no spaces."""
    slug = re.sub(r"[\W_]+", "-", unicodedata.normalize("NFC", text)).strip("-")
    return slug[:max_length].rstrip("-") or "video"


class MarkdownLlmLog:
    """One Markdown file per analysis: `DIR/<countdown>_YYYY-MM-DD/HH-MM_<video-title>.md`.

    Day and time are local time (the names are for people); inside the file times are
    UTC, as in the database. Until the title is known (metadata, or the end for a
    cache hit) the file is named after the video id, then renamed. Same minute and
    same video: `_2`, `_3`, ...

    The file is rewritten at every event (start, call, rejected answer, title, end):
    a few times per analysis. The runs are kept in memory to rewrite them; only the
    most recent MAX_RUNS_IN_MEMORY, enough for the calls that end after their run.
    """

    def __init__(self, root: Path, payloads: bool = True):
        self.dir = Path(root)
        self.payloads = payloads
        self._runs: dict[str, _MdRun] = {}
        self._lock = threading.Lock()

    # --- writing ---

    def start_run(self, run_id: str, start: RunStart) -> None:
        run = _MdRun(run_id, start)
        with self._lock:
            self._runs[run_id] = run
            while len(self._runs) > MAX_RUNS_IN_MEMORY:
                self._runs.pop(next(iter(self._runs)))
            self._write(run)

    def note_video(self, run_id: str, title: str | None) -> None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is not None and title and title != run.title:
                run.title = title
                self._write(run)

    def finish_run(self, run_id: str, outcome: RunOutcome) -> None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is not None:
                run.outcome = outcome
                self._write(run)

    def record_call(self, call: CallRecord) -> CallId | None:
        with self._lock:
            run = self._runs.get(call.run_id) if call.run_id else None
            if run is None:  # a call outside an analysis: its own small file
                start = RunStart(
                    source="manual",
                    language="-",
                    model=call.model,
                    reasoning_effort=call.reasoning_effort,
                    prompt_version="-",
                    app_version="-",
                    started_at=call.started_at,
                )
                run = _MdRun("-", start, title="manual call")
            run.calls.append(call)
            self._write(run)
            return f"{call.run_id}#{call.seq}" if call.run_id else None

    def mark_rejected(self, call_id: CallId, reason: str) -> None:
        run_id, _, seq = str(call_id).partition("#")
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return
            for call in run.calls:
                if str(call.seq) == seq:
                    call.status, call.error = "rejected", reason
            self._write(run)

    def purge_payloads(self, older_than: datetime) -> int:
        """Deletes the files of analyses older than `older_than` (they hold the
        prompts); the numbers stay in the database."""
        removed = 0
        with self._lock:
            for path in self.dir.glob("*_*/*.md"):
                modified = datetime.fromtimestamp(path.stat().st_mtime, UTC).replace(tzinfo=None)
                if modified < older_than:
                    path.unlink()
                    removed += 1
            for day in self.dir.glob("*_*/"):
                if day.is_dir() and not any(day.iterdir()):
                    day.rmdir()
        return removed

    def _write(self, run: _MdRun) -> None:
        old = run.path
        stem = self._stem(run)
        if old is None or not self._same_stem(old.stem, stem):
            run.path = self._free_path(old.parent if old else self._day(run), stem)
        run.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = run.path.with_suffix(".tmp")
        tmp.write_text(self._render(run), encoding="utf-8")
        tmp.replace(run.path)
        if old is not None and old != run.path:
            old.unlink(missing_ok=True)  # renamed: the title arrived

    def _day(self, run: _MdRun) -> Path:
        return self.dir / day_folder(_local(run.start.started_at).date())

    def _stem(self, run: _MdRun) -> str:
        name = run.video_title or run.youtube_id or "no-video"
        return f"{_local(run.start.started_at):%H-%M}_{file_slug(name)}"

    @staticmethod
    def _same_stem(current: str, stem: str) -> bool:
        """`current` is `stem` or `stem_<n>` (a duplicate in the same minute)."""
        if not current.startswith(stem):
            return False
        rest = current[len(stem) :]
        return rest == "" or (rest.startswith("_") and rest[1:].isdigit())

    def _free_path(self, folder: Path, stem: str) -> Path:
        taken = {r.path for r in self._runs.values() if r.path is not None}
        n = 1
        while True:
            path = folder / (f"{stem}.md" if n == 1 else f"{stem}_{n}.md")
            if path not in taken and not path.exists():
                return path
            n += 1

    # --- rendering ---

    def _render(self, run: _MdRun) -> str:
        start, out, calls = run.start, run.outcome, run.calls
        youtube_id = run.youtube_id
        title = run.video_title or youtube_id or "no video"
        video = "-"
        if youtube_id:
            video = f"[{youtube_id}](https://www.youtube.com/watch?v={youtube_id})"
            if run.video_title:
                video += f" {run.video_title}"
        if out is None:
            outcome = "running"
        elif out.error_code:
            outcome = f"{out.status}: `{out.error_code}` {out.error_detail or ''}".strip()
        else:
            outcome = out.status
        costs = [c.cost_usd for c in calls]
        total_cost = None if None in costs else round(sum(costs), 6)
        path = "-"
        if out and out.path:
            path = f"{out.path}, {out.chunks} chunk{'s' if out.chunks != 1 else ''}"
        rows = [
            ("Run", f"`{run.run_id}`"),
            ("Source", start.source),
            ("User", start.user_id),
            ("Web job", f"`{start.job_id}`" if start.job_id else None),
            ("Video", video),
            ("Video length", _length(out.video_duration_seconds if out else None)),
            ("Summary language", start.language),
            ("Model", f"{start.model} (reasoning {start.reasoning_effort or '-'})"),
            ("Prompt version", start.prompt_version),
            ("App version", start.app_version),
            ("Started", _when(start.started_at)),
            ("Finished", _when(out.finished_at if out else None)),
            ("Duration", _secs(out.duration_ms if out else None)),
            ("Outcome", outcome),
            ("Path", path),
            ("Report", out.report_id if out else None),
            ("LLM calls", len(calls)),
            (
                "Tokens",
                (
                    f"{sum(c.input_tokens for c in calls)} in "
                    f"({sum(c.cached_input_tokens for c in calls)} cached) / "
                    f"{sum(c.output_tokens for c in calls)} out "
                    f"({sum(c.reasoning_tokens for c in calls)} reasoning)"
                ),
            ),
            ("Cost (all calls)", _usd(total_cost)),
        ]
        lines = [f"# Analysis: {title}", "", "| | |", "| --- | --- |"]
        lines += [f"| {k} | {_cell(v)} |" for k, v in rows]
        if not calls:
            lines += [
                "",
                "No LLM calls"
                + (" (report from the cache)." if out and out.status == "cached" else "."),
            ]
            return "\n".join(lines) + "\n"

        lines += [
            "",
            "## LLM calls",
            "",
            "| # | Step | Chunk | Attempt | Status | Duration | Tokens in / out | Cost |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for c in calls:
            chunk = c.chunk_index + 1 if c.chunk_index is not None else "-"
            lines.append(
                f"| {c.seq} | {c.step} | {chunk} | {c.attempt} | {c.status} | "
                f"{_secs(c.duration_ms)} | {c.input_tokens} / {c.output_tokens} | "
                f"{_usd(c.cost_usd)} |"
            )
        for c in calls:
            chunk = f", chunk {c.chunk_index + 1}" if c.chunk_index is not None else ""
            lines += [
                "",
                f"## Call {c.seq}: {c.step}{chunk}, attempt {c.attempt}: {c.status}",
                "",
                (
                    f"- Model: {c.model} → {c.response_model or '-'}"
                    f" (reasoning {c.reasoning_effort or '-'}, max {c.max_output_tokens} output tokens)"
                ),
                f"- Time: {_when(c.started_at)}, {_secs(c.duration_ms)}",
                f"- Response id: `{c.response_id or '-'}`",
                (
                    f"- Tokens: {c.input_tokens} in ({c.cached_input_tokens} cached), "
                    f"{c.output_tokens} out ({c.reasoning_tokens} reasoning)"
                ),
                f"- Cost: {_usd(c.cost_usd)}",
            ]
            if c.output_schema:
                lines.append(f"- Output schema: `{c.output_schema}`")
            if c.error:
                lines.append(f"- Reason: {c.error}")
            if not self.payloads:
                lines += ["", "_Prompts and response not saved (LLM_LOG_PAYLOADS=false)._"]
                continue
            lang = "json" if c.output_schema and c.status != "refused" else "text"
            lines += [
                "",
                "### System prompt",
                "",
                _fence(c.system_prompt or "(none)"),
                "",
                "### User prompt",
                "",
                _fence(c.user_prompt),
                "",
                "### Response",
                "",
                _fence(c.response_text, lang) if c.response_text is not None else "(no response)",
            ]
        return "\n".join(lines) + "\n"


# --- Database and Markdown together ----------------------------------------------------


class CompositeLlmLog:
    """Writes to every log; each one is best effort on its own, so a database error
    does not stop the Markdown file and the other way round. Reading (`main.py logs`)
    uses the first log, the database."""

    def __init__(self, *logs: LlmLog):
        self.logs = logs

    def start_run(self, run_id: str, start: RunStart) -> None:
        for log in self.logs:
            _safe("start the run", log.start_run, run_id, start)

    def note_video(self, run_id: str, title: str | None) -> None:
        for log in self.logs:
            if hasattr(log, "note_video"):
                _safe("note the video", log.note_video, run_id, title)

    def finish_run(self, run_id: str, outcome: RunOutcome) -> None:
        for log in self.logs:
            _safe("finish the run", log.finish_run, run_id, outcome)

    def record_call(self, call: CallRecord) -> CallId | None:
        return tuple(_safe("record the call", log.record_call, call) for log in self.logs)

    def mark_rejected(self, call_id: CallId, reason: str) -> None:
        for log, child_id in zip(self.logs, call_id, strict=True):
            if child_id is not None:
                _safe("mark the call as rejected", log.mark_rejected, child_id, reason)

    def purge_payloads(self, older_than: datetime) -> int:
        return sum(
            _safe("delete old prompts and responses", log.purge_payloads, older_than) or 0
            for log in self.logs
        )

    def list_runs(self, *args, **kwargs) -> list[dict]:
        return self.logs[0].list_runs(*args, **kwargs)

    def get_run(self, run_id: str) -> tuple[dict, list[dict]] | None:
        return self.logs[0].get_run(run_id)
