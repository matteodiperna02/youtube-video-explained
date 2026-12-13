"""PocketFlow nodes (docs/design.md, section 5).

Error strategy (design.md, section 6.1):
- temporary errors are raised in `exec` -> PocketFlow retries (max_retries, wait);
  after the last attempt `exec_fallback` turns them into an AnalysisError;
- definitive errors are *returned* by `exec` as a `Failure` and raised in `post`,
  so they are never retried (e.g. no new YouTube request after `youtube_blocked`).
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from pocketflow import Node

from app.core.errors import AnalysisError
from app.core.prompts import (
    LANGUAGE_NAMES,
    PROMPT_VERSION,
    SUMMARIZE_LOW_SPEECH,
    SUMMARIZE_WHOLE,
    SYSTEM,
    key_points_target,
    section_target,
)
from app.core.schemas import (
    Chunk,
    Report,
    ReportMeta,
    ReportSummary,
    Summary,
    Transcript,
    Usage,
    VideoInfo,
)
from app.db.stores import ReportStore, TranscriptStore, report_key
from app.utils.call_llm import call_llm_structured
from app.utils.chunking import format_timestamp, single_chunk, snap_to_marker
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


def _check_duration(seconds: int | None, max_seconds: int) -> None:
    if seconds is not None and seconds > max_seconds:
        raise AnalysisError(
            "video_too_long",
            detail=f"{seconds}s > {max_seconds}s",
            max_hours=round(max_seconds / 3600),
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

    def post(self, shared, prep_res, exec_res):
        shared["from_cache"] = exec_res is not None
        if exec_res is not None:
            shared["report"] = exec_res
            logger.info("Report found in cache: %s", report_key(*prep_res))
            return "cached"
        return "new"


class FetchMetadata(Node):
    def __init__(self, max_video_seconds: int, **kwargs):
        super().__init__(**kwargs)
        self.max_video_seconds = max_video_seconds

    def prep(self, shared):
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
        logger.info("Title: %s", video.title)


class FetchTranscript(Node):
    def __init__(self, transcript_store: TranscriptStore, max_video_seconds: int, **kwargs):
        super().__init__(**kwargs)
        self.transcript_store = transcript_store
        self.max_video_seconds = max_video_seconds

    def prep(self, shared):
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
        _check_duration(video.duration_seconds, self.max_video_seconds)
        shared["transcript"] = transcript


class ChunkTranscript(Node):
    """Phase 3: the whole transcript is one chunk (Map-Reduce, `multi`, is Phase 4)."""

    def prep(self, shared):
        return shared["transcript"]

    def exec(self, transcript: Transcript):
        if not transcript.segments:
            return Failure(AnalysisError("no_transcript", detail="empty transcript"))
        return [single_chunk(transcript.segments)]

    def post(self, shared, prep_res, exec_res):
        shared["chunks"] = _raise_if_failure(exec_res)
        logger.info("Chunks: %d (~%d tokens)", len(exec_res), sum(c.tokens for c in exec_res))
        return "single"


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
        raise ValueError("Invalid summary: " + "; ".join(problems))

    # Timestamps come from the transcript, not from the model (RNF, Phase 1 section 7).
    for section in summary.sections:
        section.start_seconds = snap_to_marker(section.start_seconds, markers)
    summary.sections.sort(key=lambda s: s.start_seconds)
    return summary


class SummarizeWhole(Node):
    def prep(self, shared):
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
        summary, usage = call_llm_structured(prompt, Summary, system=system)
        return validate_summary(summary, chunk.markers, data["low_speech"]), usage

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
    def __init__(self, report_store: ReportStore, **kwargs):
        super().__init__(**kwargs)
        self.report_store = report_store

    def prep(self, shared):
        return shared["report"], shared.get("from_cache", False)

    def exec(self, prep_res):
        report, from_cache = prep_res
        if from_cache:
            return None  # Phase 5: add the entry to the user's history here
        return self.report_store.save(report, PROMPT_VERSION)

    def exec_fallback(self, prep_res, exc):
        logger.error("Report not saved (%r): it is returned anyway", exc)

    def post(self, shared, prep_res, exec_res):
        report = prep_res[0]
        shared["report_id"] = exec_res or report_key(
            report["video"]["id"], report["summary"]["language"], PROMPT_VERSION
        )


class RenderReport(Node):
    def prep(self, shared):
        return shared["report"], shared["request"].get("format", "md")

    def exec(self, prep_res):
        return render_report(*prep_res)

    def post(self, shared, prep_res, exec_res):
        shared["output"] = exec_res
