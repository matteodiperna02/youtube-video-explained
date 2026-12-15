"""Use case "analyze a video": shared by the CLI (now) and the web API (Phase 6)."""

import asyncio
from dataclasses import dataclass

from app.config import Settings
from app.core.flow import create_flow
from app.db.stores import HistoryStore, ReportStore, TranscriptStore
from app.services.backend import Backend, open_backend


@dataclass
class AnalysisResult:
    output: str  # rendered report (md, html or json)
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
    retry_wait: float = 5,
) -> AnalysisResult:
    """Run the flow. Raises AnalysisError with a user-facing message on failure.

    Stores given one by one (tests) win over `backend`; without either, the
    backend is chosen from the settings (MySQL if DATABASE_URL is set).
    """
    settings = settings or Settings.from_env()
    if report_store is None or transcript_store is None:
        backend = backend or open_backend(settings)
        report_store = report_store or backend.report_store
        transcript_store = transcript_store or backend.transcript_store
        history_store = history_store or backend.history_store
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
    shared = {"request": {"url": url, "language": language, "format": fmt, "user_id": user_id}}
    await flow.run_async(shared)
    return AnalysisResult(
        output=shared["output"],
        report=shared["report"],
        report_id=shared["report_id"],
        from_cache=shared["from_cache"],
        in_history=shared.get("in_history", False),
    )


def analyze(url: str, language: str = "it", fmt: str = "md", **kwargs) -> AnalysisResult:
    """Sync wrapper for the CLI; the web API (Phase 6) awaits `analyze_async`."""
    return asyncio.run(analyze_async(url, language, fmt, **kwargs))
