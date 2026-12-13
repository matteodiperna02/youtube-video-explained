"""The analysis flow (docs/design.md, section 2).

    ValidateURL >> CheckCache
    CheckCache - "cached" >> SaveReport
    CheckCache - "new"    >> FetchMetadata >> FetchTranscript >> ChunkTranscript
    ChunkTranscript - "single" >> SummarizeWhole >> BuildReport >> SaveReport
    SaveReport >> RenderReport

The "multi" branch (SummarizeChunks >> CombineSummary) is added in Phase 4.
"""

from pocketflow import Flow

from app.core.nodes import (
    BuildReport,
    CheckCache,
    ChunkTranscript,
    FetchMetadata,
    FetchTranscript,
    RenderReport,
    SaveReport,
    SummarizeWhole,
    ValidateURL,
)
from app.db.stores import ReportStore, TranscriptStore


def create_flow(
    *,
    report_store: ReportStore,
    transcript_store: TranscriptStore,
    model: str,
    max_video_seconds: int = 3 * 3600,
    retry_wait: float = 5,
) -> Flow:
    validate = ValidateURL()
    check_cache = CheckCache(report_store, max_retries=2, wait=min(retry_wait, 1))
    metadata = FetchMetadata(max_video_seconds, max_retries=3, wait=retry_wait)
    transcript = FetchTranscript(
        transcript_store, max_video_seconds, max_retries=2, wait=retry_wait
    )
    chunk = ChunkTranscript()
    summarize = SummarizeWhole(max_retries=3, wait=retry_wait)
    build = BuildReport(model)
    save = SaveReport(report_store, max_retries=2, wait=min(retry_wait, 1))
    render = RenderReport()

    validate >> check_cache
    check_cache - "cached" >> save
    check_cache - "new" >> metadata
    metadata >> transcript >> chunk
    chunk - "single" >> summarize
    summarize >> build >> save
    save >> render

    return Flow(start=validate)
