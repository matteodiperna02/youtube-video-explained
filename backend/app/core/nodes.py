"""PocketFlow nodes (docs/design.md, section 5).

Error strategy (design.md, section 6.1):
- temporary errors are raised in `exec` -> PocketFlow retries (max_retries, wait);
  after the last attempt `exec_fallback` turns them into an AnalysisError;
- definitive errors are *returned* by `exec` as a `Failure` and raised in `post`,
  so they are never retried (e.g. no new YouTube request after `youtube_blocked`).
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from pocketflow import AsyncParallelBatchNode, BatchNode, Node

from app.core.errors import AnalysisError
from app.core.progress import report as progress
from app.core.prompts import (
    COMBINE,
    LANGUAGE_NAMES,
    PROMPT_VERSION,
    SUMMARIZE_CHUNK,
    SUMMARIZE_LOW_SPEECH,
    SUMMARIZE_WHOLE,
    SYSTEM,
    key_points_target,
    section_target,
)
from app.core.schemas import (
    Chunk,
    ChunkNotes,
    Report,
    ReportMeta,
    ReportSummary,
    Summary,
    Transcript,
    Usage,
    VideoInfo,
)
from app.db.stores import (
    HistoryStore,
    ReportStore,
    StoredReport,
    TranscriptStore,
    report_key,
)
from app.services.llm_log import mark_rejected, note_video
from app.utils.call_llm import acall_llm_structured, call_llm_structured
from app.utils.chunking import chunk_transcript, format_timestamp, snap_to_marker
from app.utils.language import foreign_script_words
from app.utils.render import render_report
from app.utils.youtube import fetch_transcript, get_video_metadata, parse_video_url

logger = logging.getLogger(__name__)

LOW_SPEECH_WORDS = 150


@dataclass
class Failure:
    """A definitive error returned (not raised) by `exec`, so it is not retried."""

    error: AnalysisError


def _definitive_as_value(fn, *args):
    """Run `fn`; return definitive AnalysisErrors as Failure, re-raise the others."""
    try:
        return fn(*args)
    except AnalysisError as e:
        if e.retryable:
            raise
        return Failure(e)


def _raise_if_failure(result):
    if isinstance(result, Failure):
        raise result.error
    return result


def _youtube_fallback(exc: Exception):
    if isinstance(exc, AnalysisError):
        raise exc
    raise AnalysisError("youtube_unavailable", detail=repr(exc)) from exc


def _accepted(usage: Usage, check):
    """Run the validation of an answer; if it refuses it, mark the call `rejected` in
    the analysis log (its tokens were paid) and re-raise, so PocketFlow retries."""
    try:
        return check()
    except ValueError as e:
        mark_rejected(usage.call_id, str(e))
        raise


def _check_duration(seconds: int | None, max_seconds: int) -> None:
    if seconds is not None and seconds > max_seconds:
        raise AnalysisError(
            "video_too_long",
            detail=f"{seconds}s > {max_seconds}s",
            max_hours=round(max_seconds / 3600),
        )


def _report_video(shared, video: VideoInfo) -> None:
    progress(
        shared.get("progress"), "set_video", video.title, video.channel, video.duration_seconds
    )


class ValidateURL(Node):
    def prep(self, shared):
        return shared["request"]["url"]

    def exec(self, url):
        return _definitive_as_value(parse_video_url, url)

    def post(self, shared, prep_res, exec_res):
        shared["video_id"] = _raise_if_failure(exec_res)
        logger.info("Video id: %s", shared["video_id"])


class CheckCache(Node):
    def __init__(self, report_store: ReportStore, **kwargs):
        super().__init__(**kwargs)
        self.report_store = report_store

    def prep(self, shared):
        return shared["video_id"], shared["request"]["language"], PROMPT_VERSION

    def exec(self, key):
        return self.report_store.get(*key)

    def exec_fallback(self, prep_res, exc):
        logger.warning("Cache not available (%r): the video will be processed", exc)

    def post(self, shared, prep_res, exec_res: StoredReport | None):
        shared["from_cache"] = exec_res is not None
        if exec_res is not None:
            shared["report"] = exec_res.report
            shared["report_id"] = exec_res.id
            logger.info("Report found in cache: %s (id %s)", report_key(*prep_res), exec_res.id)
            return "cached"
        return "new"


class FetchMetadata(Node):
    def __init__(self, max_video_seconds: int, **kwargs):
        super().__init__(**kwargs)
        self.max_video_seconds = max_video_seconds

    def prep(self, shared):
        progress(shared.get("progress"), "start", "metadata")
        return shared["video_id"]

    def exec(self, video_id):
        return _definitive_as_value(get_video_metadata, video_id)

    def exec_fallback(self, prep_res, exc):
        _youtube_fallback(exc)

    def post(self, shared, prep_res, exec_res):
        video: VideoInfo = _raise_if_failure(exec_res)
        _check_duration(video.duration_seconds, self.max_video_seconds)
        shared["video"] = video
        shared["metadata_source"] = "oembed"  # YouTube Data API: open point
        note_video(video.title)  # names the analysis log file
        _report_video(shared, video)
        logger.info("Title: %s", video.title)


class FetchTranscript(Node):
    def __init__(self, transcript_store: TranscriptStore, max_video_seconds: int, **kwargs):
        super().__init__(**kwargs)
        self.transcript_store = transcript_store
        self.max_video_seconds = max_video_seconds

    def prep(self, shared):
        progress(shared.get("progress"), "start", "transcript")
        video_id = shared["video_id"]
        return video_id, self.transcript_store.get(video_id)

    def exec(self, prep_res):
        video_id, saved = prep_res
        if saved is not None:
            return saved, False  # no request to YouTube (RNF-11)
        result = _definitive_as_value(fetch_transcript, video_id)
        return result if isinstance(result, Failure) else (result, True)

    def exec_fallback(self, prep_res, exc):
        _youtube_fallback(exc)

    def post(self, shared, prep_res, exec_res):
        transcript, is_new = _raise_if_failure(exec_res)
        if is_new:
            self.transcript_store.save(transcript)
        logger.info(
            "Transcript %s: %s, %s, %d segments, ~%d s",
            "downloaded" if is_new else "from store",
            transcript.language_code,
            "auto-generated" if transcript.is_generated else "manual",
            len(transcript.segments),
            transcript.end_seconds,
        )
        video: VideoInfo = shared["video"]
        if video.duration_seconds is None:  # oEmbed has no duration
            video.duration_seconds = transcript.end_seconds
            _report_video(shared, video)
        _check_duration(video.duration_seconds, self.max_video_seconds)
        shared["transcript"] = transcript


class ChunkTranscript(Node):
    """Split the transcript: one chunk -> "single", more chunks -> "multi" (Map-Reduce)."""

    def __init__(self, max_tokens: int = 6000, overlap_seconds: int = 30, **kwargs):
        super().__init__(**kwargs)
        self.max_tokens = max_tokens
        self.overlap_seconds = overlap_seconds

    def prep(self, shared):
        return shared["transcript"]

    def exec(self, transcript: Transcript):
        if not transcript.segments:
            return Failure(AnalysisError("no_transcript", detail="empty transcript"))
        return chunk_transcript(transcript.segments, self.max_tokens, self.overlap_seconds)

    def post(self, shared, prep_res, exec_res):
        shared["chunks"] = _raise_if_failure(exec_res)
        logger.info(
            "Chunks: %d (%s tokens)", len(exec_res), "+".join(str(c.tokens) for c in exec_res)
        )
        return "single" if len(exec_res) == 1 else "multi"


def validate_summary(summary: Summary, markers: list[int], low_speech: bool) -> Summary:
    """Check the LLM output; raise ValueError (-> retry) if it is not acceptable."""
    problems = []
    if not summary.tldr.strip() or not summary.conclusions.strip():
        problems.append("empty tldr or conclusions")
    if not summary.sections or len(summary.sections) > 15:
        problems.append(f"{len(summary.sections)} sections (expected 1-15)")
    if not low_speech and not 3 <= len(summary.key_points) <= 12:
        problems.append(f"{len(summary.key_points)} key points (expected 5-10)")

    texts = [summary.tldr, summary.conclusions, *summary.key_points]
    texts += [t for s in summary.sections for t in (s.title, s.content)]
    foreign = foreign_script_words(" ".join(texts))
    if foreign:
        problems.append(f"words in another script: {foreign[:5]}")

    if problems:
        logger.warning("Invalid summary (will retry): %s", "; ".join(problems))
        raise ValueError("Invalid summary: " + "; ".join(problems))

    # Timestamps come from the transcript, not from the model (RNF, Phase 1 section 7).
    for section in summary.sections:
        section.start_seconds = snap_to_marker(section.start_seconds, markers)
    summary.sections.sort(key=lambda s: s.start_seconds)
    return summary


class SummarizeWhole(Node):
    def prep(self, shared):
        progress(shared.get("progress"), "start", "summarize")
        transcript: Transcript = shared["transcript"]
        return {
            "chunk": shared["chunks"][0],
            "video": shared["video"],
            "language": shared["request"]["language"],
            "low_speech": transcript.word_count < LOW_SPEECH_WORDS,
        }

    def exec(self, data):
        chunk: Chunk = data["chunk"]
        video: VideoInfo = data["video"]
        duration = video.duration_seconds or chunk.end_seconds
        template = SUMMARIZE_LOW_SPEECH if data["low_speech"] else SUMMARIZE_WHOLE
        prompt = template.format(
            title=video.title,
            channel=video.channel or "unknown",
            duration=format_timestamp(duration),
            key_points=key_points_target(duration),
            sections=section_target(duration),
            transcript=chunk.text,
        )
        system = SYSTEM.format(language=LANGUAGE_NAMES[data["language"]])
        if self.cur_retry:
            logger.info("Summary attempt %d", self.cur_retry + 1)
        step = "summarize_low_speech" if data["low_speech"] else "summarize_whole"
        summary, usage = call_llm_structured(prompt, Summary, system=system, step=step)
        summary = _accepted(
            usage, lambda: validate_summary(summary, chunk.markers, data["low_speech"])
        )
        return summary, usage

    def exec_fallback(self, prep_res, exc):
        raise AnalysisError("summary_failed", detail=repr(exc)) from exc

    def post(self, shared, prep_res, exec_res):
        summary, usage = exec_res
        shared["summary"] = summary
        shared["low_speech"] = prep_res["low_speech"]
        shared["usage"] = shared.get("usage", Usage()).add(usage)
        logger.info(
            "Summary: %d key points, %d sections; %d+%d tokens, $%s",
            len(summary.key_points),
            len(summary.sections),
            usage.input_tokens,
            usage.output_tokens,
            usage.cost_usd,
        )


def validate_notes(notes: ChunkNotes, chunk: Chunk) -> ChunkNotes:
    """Check the notes of one chunk; raise ValueError (-> retry) if not acceptable."""
    problems = []
    # The prompt asks for 1-4; up to 6 is accepted (notes are only an intermediate step).
    if not 1 <= len(notes.sections) <= 6:
        problems.append(f"{len(notes.sections)} sections (expected 1-6)")
    if any(not s.title.strip() or not s.content.strip() for s in notes.sections):
        problems.append("empty section title or content")
    texts = [*notes.key_facts] + [t for s in notes.sections for t in (s.title, s.content)]
    foreign = foreign_script_words(" ".join(texts))
    if foreign:
        problems.append(f"words in another script: {foreign[:5]}")
    if problems:
        message = f"Invalid notes for chunk {chunk.index}: " + "; ".join(problems)
        logger.warning("%s (will retry)", message)
        raise ValueError(message)

    # Timestamps inside the range of this chunk (roadmap 4.5).
    for section in notes.sections:
        section.start_seconds = snap_to_marker(section.start_seconds, chunk.markers)
    notes.sections.sort(key=lambda s: s.start_seconds)
    return notes


def _chunk_items(shared) -> list[dict]:
    chunks: list[Chunk] = shared["chunks"]
    video: VideoInfo = shared["video"]
    system = SYSTEM.format(language=LANGUAGE_NAMES[shared["request"]["language"]])
    progress(shared.get("progress"), "start", "map", chunks_total=len(chunks))
    return [
        {
            "chunk": chunk,
            "progress": shared.get("progress"),
            "system": system,
            "prompt": SUMMARIZE_CHUNK.format(
                title=video.title,
                channel=video.channel or "unknown",
                part=chunk.index + 1,
                parts=len(chunks),
                start=format_timestamp(chunk.start_seconds),
                end=format_timestamp(chunk.end_seconds),
                transcript=chunk.text,
            ),
        }
        for chunk in chunks
    ]


def _save_notes(shared, results: list[tuple[ChunkNotes, Usage]]) -> None:
    shared["chunk_notes"] = [notes for notes, _ in results]
    usage = shared.get("usage", Usage())
    for _, u in results:
        usage = usage.add(u)
    shared["usage"] = usage
    logger.info(
        "Map: %d chunks, %d sections; %d+%d tokens",
        len(results),
        sum(len(n.sections) for n, _ in results),
        sum(u.input_tokens for _, u in results),
        sum(u.output_tokens for _, u in results),
    )


class SummarizeChunks(BatchNode):
    """Map, sequential: one LLM call per chunk, one after the other."""

    def prep(self, shared):
        return _chunk_items(shared)

    def exec(self, item):
        if self.cur_retry:
            logger.info("Chunk %d attempt %d", item["chunk"].index, self.cur_retry + 1)
        chunk: Chunk = item["chunk"]
        notes, usage = call_llm_structured(
            item["prompt"], ChunkNotes, system=item["system"], step="map", chunk_index=chunk.index
        )
        accepted = _accepted(usage, lambda: validate_notes(notes, chunk))
        progress(item["progress"], "chunk_done")
        return accepted, usage

    def exec_fallback(self, prep_res, exc):
        raise AnalysisError("summary_failed", detail=repr(exc)) from exc

    def post(self, shared, prep_res, exec_res):
        _save_notes(shared, exec_res)


class SummarizeChunksParallel(AsyncParallelBatchNode):
    """Map, parallel: chunks summarized concurrently, at most `concurrency` at a time."""

    def __init__(self, concurrency: int = 4, **kwargs):
        super().__init__(**kwargs)
        self.concurrency = concurrency

    async def prep_async(self, shared):
        # The semaphore belongs to the running event loop, so it is made here.
        semaphore = asyncio.Semaphore(self.concurrency)
        return [{**item, "semaphore": semaphore} for item in _chunk_items(shared)]

    async def exec_async(self, item):
        chunk: Chunk = item["chunk"]
        async with item["semaphore"]:
            notes, usage = await acall_llm_structured(
                item["prompt"],
                ChunkNotes,
                system=item["system"],
                step="map",
                chunk_index=chunk.index,
            )
        accepted = _accepted(usage, lambda: validate_notes(notes, chunk))
        progress(item["progress"], "chunk_done")
        return accepted, usage

    async def exec_fallback_async(self, prep_res, exc):
        raise AnalysisError("summary_failed", detail=repr(exc)) from exc

    async def post_async(self, shared, prep_res, exec_res):
        _save_notes(shared, exec_res)


def format_notes(chunks: list[Chunk], notes: list[ChunkNotes]) -> str:
    parts = []
    for chunk, n in zip(chunks, notes, strict=True):
        span = f"{format_timestamp(chunk.start_seconds)}-{format_timestamp(chunk.end_seconds)}"
        lines = [f"PART {chunk.index + 1} ({span})", "Sections:"]
        lines += [
            f"[{s.start_seconds}s = {format_timestamp(s.start_seconds)}] {s.title}: {s.content}"
            for s in n.sections
        ]
        if n.key_facts:
            lines.append("Facts:")
            lines += [f"- {fact}" for fact in n.key_facts]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def check_coverage(summary: Summary, chunks: list[Chunk]) -> None:
    """Every chunk must contain the start of a section: no part of the video is lost."""
    starts = [s.start_seconds for s in summary.sections]
    missing = [
        c.index + 1
        for c in chunks
        if not any(c.start_seconds <= t <= c.end_seconds for t in starts)
    ]
    if missing:
        message = f"Invalid summary: no section in parts {missing} of {len(chunks)}"
        logger.warning("%s (will retry)", message)
        raise ValueError(message)


class CombineSummary(Node):
    """Reduce: one LLM call that merges the notes of all chunks into the Summary."""

    def prep(self, shared):
        progress(shared.get("progress"), "start", "combine")
        return {
            "chunks": shared["chunks"],
            "notes": shared["chunk_notes"],
            "video": shared["video"],
            "language": shared["request"]["language"],
        }

    def exec(self, data):
        chunks: list[Chunk] = data["chunks"]
        notes: list[ChunkNotes] = data["notes"]
        video: VideoInfo = data["video"]
        duration = video.duration_seconds or chunks[-1].end_seconds
        prompt = COMBINE.format(
            title=video.title,
            channel=video.channel or "unknown",
            duration=format_timestamp(duration),
            parts=len(chunks),
            key_points=key_points_target(duration),
            sections=section_target(duration),
            notes=format_notes(chunks, notes),
        )
        system = SYSTEM.format(language=LANGUAGE_NAMES[data["language"]])
        if self.cur_retry:
            logger.info("Combine attempt %d", self.cur_retry + 1)
        summary, usage = call_llm_structured(prompt, Summary, system=system, step="combine")
        # Valid starts are the starts of the notes' sections (already snapped to markers).
        markers = sorted({s.start_seconds for n in notes for s in n.sections})

        def check():
            valid = validate_summary(summary, markers, low_speech=False)
            check_coverage(valid, chunks)
            return valid

        return _accepted(usage, check), usage

    def exec_fallback(self, prep_res, exc):
        raise AnalysisError("summary_failed", detail=repr(exc)) from exc

    def post(self, shared, prep_res, exec_res):
        summary, usage = exec_res
        shared["summary"] = summary
        shared["low_speech"] = False
        shared["usage"] = shared.get("usage", Usage()).add(usage)
        logger.info(
            "Reduce: %d key points, %d sections; %d+%d tokens",
            len(summary.key_points),
            len(summary.sections),
            usage.input_tokens,
            usage.output_tokens,
        )


class BuildReport(Node):
    def __init__(self, model: str, **kwargs):
        super().__init__(**kwargs)
        self.model = model

    def prep(self, shared):
        return shared

    def exec(self, shared):
        transcript: Transcript = shared["transcript"]
        usage: Usage = shared.get("usage", Usage())
        report = Report(
            video=shared["video"],
            summary=ReportSummary(
                language=shared["request"]["language"], **shared["summary"].model_dump()
            ),
            meta=ReportMeta(
                transcript_language=transcript.language_code,
                transcript_auto_generated=transcript.is_generated,
                low_speech=shared.get("low_speech", False),
                metadata_source=shared.get("metadata_source", "oembed"),
                model=self.model,
                prompt_version=PROMPT_VERSION,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=usage.cost_usd,
                created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            ),
        )
        return report.model_dump(mode="json")

    def post(self, shared, prep_res, exec_res):
        shared["report"] = exec_res


class SaveReport(Node):
    """Saves a new report and adds it to the user's history (RF-11).

    A report from the cache is not saved again, but it still goes to the history
    of the user who asked for it. Both writes are idempotent, so a retry after a
    half-done attempt is safe.
    """

    def __init__(
        self, report_store: ReportStore, history_store: HistoryStore | None = None, **kwargs
    ):
        super().__init__(**kwargs)
        self.report_store = report_store
        self.history_store = history_store

    def prep(self, shared):
        progress(shared.get("progress"), "start", "save")
        return (
            shared["report"],
            shared.get("from_cache", False),
            shared.get("report_id"),
            shared["request"].get("user_id"),
        )

    def exec(self, prep_res):
        report, from_cache, report_id, user_id = prep_res
        if not from_cache:
            report_id = self.report_store.save(report, PROMPT_VERSION)
        in_history = False
        if user_id is not None and self.history_store is not None:
            self.history_store.add(user_id, report_id)
            in_history = True
        return report_id, in_history

    def exec_fallback(self, prep_res, exc):
        logger.error("Report or history entry not saved (%r): the report is returned anyway", exc)
        return None, False

    def post(self, shared, prep_res, exec_res):
        report, _, cached_id, _ = prep_res
        report_id, in_history = exec_res
        shared["report_id"] = (
            report_id
            or cached_id
            or report_key(report["video"]["id"], report["summary"]["language"], PROMPT_VERSION)
        )
        shared["in_history"] = in_history


class RenderReport(Node):
    def prep(self, shared):
        return shared["report"], shared["request"].get("format", "md")

    def exec(self, prep_res):
        return render_report(*prep_res)

    def post(self, shared, prep_res, exec_res):
        shared["output"] = exec_res
