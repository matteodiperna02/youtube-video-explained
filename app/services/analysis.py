"""Use case "analyze a video": shared by the CLI (now) and the web API (Phase 6)."""

from dataclasses import dataclass

from app.config import Settings
from app.core.flow import create_flow
from app.db.stores import FileReportStore, FileTranscriptStore, ReportStore, TranscriptStore


@dataclass
class AnalysisResult:
    output: str  # rendered report (md, html or json)
    report: dict  # canonical JSON report
    report_id: str
    from_cache: bool


def analyze(
    url: str,
    language: str = "it",
    fmt: str = "md",
    *,
    settings: Settings | None = None,
    report_store: ReportStore | None = None,
    transcript_store: TranscriptStore | None = None,
    retry_wait: float = 5,
) -> AnalysisResult:
    """Run the flow. Raises AnalysisError with a user-facing message on failure."""
    settings = settings or Settings.from_env()
    flow = create_flow(
        report_store=report_store or FileReportStore(settings.data_dir),
        transcript_store=transcript_store or FileTranscriptStore(settings.data_dir),
        model=settings.llm_model,
        max_video_seconds=settings.max_video_seconds,
        retry_wait=retry_wait,
    )
    shared = {"request": {"url": url, "language": language, "format": fmt, "user_id": None}}
    flow.run(shared)
    return AnalysisResult(
        output=shared["output"],
        report=shared["report"],
        report_id=shared["report_id"],
        from_cache=shared["from_cache"],
    )
