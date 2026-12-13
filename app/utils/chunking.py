"""Transcript text for the LLM: token estimate, timestamps, [m:ss] markers and chunks.

Short transcripts become a single chunk (one LLM call). Long ones are split into
balanced chunks for the Map-Reduce branch (Phase 4.1).
"""

import math

from app.core.schemas import Chunk, Segment

CHARS_PER_TOKEN = 4.8  # measured in Phase 1 on English transcripts
MARKER_EVERY_SECONDS = 30


def estimate_tokens(text: str) -> int:
    return round(len(text) / CHARS_PER_TOKEN)


def format_timestamp(seconds: float) -> str:
    """0 -> '0:00', 754 -> '12:34', 6125 -> '1:42:05'."""
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_for_llm(
    segments: list[Segment], every_seconds: int = MARKER_EVERY_SECONDS
) -> tuple[str, list[int]]:
    """Join segments into paragraphs, each starting with a `[m:ss]` marker.

    A new paragraph (and marker) starts at the first segment at least `every_seconds`
    after the previous marker. Returns the text and the marker seconds.
    """
    paragraphs: list[str] = []
    markers: list[int] = []
    current: list[str] = []
    last_marker: float | None = None

    for seg in segments:
        text = " ".join(seg.text.split())  # collapse newlines and double spaces
        if not text:
            continue
        if last_marker is None or seg.start - last_marker >= every_seconds:
            if current:
                paragraphs.append(" ".join(current))
            marker = int(seg.start)
            markers.append(marker)
            last_marker = seg.start
            current = [f"[{format_timestamp(marker)}]", text]
        else:
            current.append(text)
    if current:
        paragraphs.append(" ".join(current))
    return "\n".join(paragraphs), markers


def _make_chunk(index: int, segments: list[Segment]) -> Chunk:
    text, markers = format_for_llm(segments)
    return Chunk(
        index=index,
        start_seconds=int(segments[0].start) if segments else 0,
        end_seconds=int(segments[-1].start + segments[-1].duration) if segments else 0,
        text=text,
        markers=markers,
        tokens=estimate_tokens(text),
    )


def single_chunk(segments: list[Segment]) -> Chunk:
    """The whole transcript as one chunk, starting at 0:00."""
    chunk = _make_chunk(0, segments)
    chunk.start_seconds = 0
    return chunk


def chunk_transcript(
    segments: list[Segment], max_tokens: int = 6000, overlap_seconds: int = 30
) -> list[Chunk]:
    """Split at segment boundaries into chunks of about the same size (<= max_tokens).

    Consecutive chunks overlap by about `overlap_seconds`, so a topic that starts at
    the end of one chunk is also seen at the beginning of the next.
    """
    if not segments:
        return []
    sizes = [estimate_tokens(s.text) + 1 for s in segments]
    total = sum(sizes)
    if total <= max_tokens:
        return [single_chunk(segments)]

    # each chunk also repeats ~overlap_seconds of the previous one
    duration = max(segments[-1].start + segments[-1].duration - segments[0].start, 1)
    overlap_tokens = min(total / duration * overlap_seconds, max_tokens / 4)
    count = math.ceil((total - overlap_tokens) / (max_tokens - overlap_tokens))
    target = (total - overlap_tokens) / count + overlap_tokens
    chunks: list[Chunk] = []
    start = 0
    while start < len(segments):
        end, tokens = start, 0
        while end < len(segments) and (tokens < target or end == start):
            tokens += sizes[end]
            end += 1
        rest = sum(sizes[end:])
        if rest < 0.3 * target and tokens + rest <= max_tokens:  # no tiny last chunk
            end = len(segments)
        chunks.append(_make_chunk(len(chunks), segments[start:end]))
        if end >= len(segments):
            break
        # step back so the next chunk repeats the last ~overlap_seconds
        next_start = end
        boundary = segments[end].start - overlap_seconds
        while next_start > start + 1 and segments[next_start - 1].start >= boundary:
            next_start -= 1
        start = next_start
    chunks[0].start_seconds = 0
    return chunks


def snap_to_marker(seconds: int, markers: list[int]) -> int:
    """Closest marker to `seconds` (the LLM may return a value that is not a marker)."""
    if not markers:
        return 0
    return min(markers, key=lambda m: abs(m - seconds))
