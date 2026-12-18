"""The analysis flow (docs/design.md, section 2).

    ValidateURL >> CheckCache
    CheckCache - "cached" >> SaveReport
    CheckCache - "new"    >> FetchMetadata >> FetchTranscript >> ChunkTranscript
    ChunkTranscript - "single" >> SummarizeWhole >> BuildReport
    ChunkTranscript - "multi"  >> SummarizeChunks(Parallel) >> CombineSummary >> BuildReport
    BuildReport >> SaveReport >> RenderReport

SaveReport also adds the report to the user's history when `request.user_id` is set
and a history store is given (Phase 5).

It is an AsyncFlow because the Map step can run the chunks in parallel
(AsyncParallelBatchNode); the other nodes are sync and AsyncFlow runs them as they are.
"""

from pocketflow import AsyncFlow

from app.core.nodes import (
    BuildReport,
    CheckCache,
    ChunkTranscript,
    CombineSummary,
    FetchMetadata,
    FetchTranscript,
    RenderReport,
    SaveReport,
    SummarizeChunks,
    SummarizeChunksParallel,
    SummarizeWhole,
    ValidateURL,
)
from app.db.stores import HistoryStore, ReportStore, TranscriptStore


def create_flow(
    *,
    report_store: ReportStore,
    transcript_store: TranscriptStore,
    history_store: HistoryStore | None = None,
    model: str,
    max_video_seconds: int = 3 * 3600,
    chunk_max_tokens: int = 6000,
    chunk_overlap_seconds: int = 30,
    map_concurrency: int = 4,
    retry_wait: float = 5,
) -> AsyncFlow:
    validate = ValidateURL()
    check_cache = CheckCache(report_store, max_retries=2, wait=min(retry_wait, 1))
    metadata = FetchMetadata(max_video_seconds, max_retries=3, wait=retry_wait)
    transcript = FetchTranscript(
        transcript_store, max_video_seconds, max_retries=2, wait=retry_wait
    )
    chunk = ChunkTranscript(chunk_max_tokens, chunk_overlap_seconds)
    summarize = SummarizeWhole(max_retries=3, wait=retry_wait)
    if map_concurrency > 1:
        summarize_chunks = SummarizeChunksParallel(map_concurrency, max_retries=3, wait=retry_wait)
    else:
        summarize_chunks = SummarizeChunks(max_retries=3, wait=retry_wait)
    combine = CombineSummary(max_retries=3, wait=retry_wait)
    build = BuildReport(model)
    save = SaveReport(report_store, history_store, max_retries=2, wait=min(retry_wait, 1))
    render = RenderReport()

    validate >> check_cache
    check_cache - "cached" >> save
    check_cache - "new" >> metadata
    metadata >> transcript >> chunk
    chunk - "single" >> summarize
    chunk - "multi" >> summarize_chunks
    summarize >> build
    summarize_chunks >> combine >> build
    build >> save
    save >> render

    return AsyncFlow(start=validate)
