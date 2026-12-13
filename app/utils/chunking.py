"""Transcript text for the LLM: token estimate, timestamps and [m:ss] markers.

Phase 3 sends the whole transcript as a single chunk; splitting into several chunks
(Map-Reduce) is Phase 4.1.
"""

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


def single_chunk(segments: list[Segment]) -> Chunk:
    """The whole transcript as one chunk (Phase 3)."""
    text, markers = format_for_llm(segments)
    end = int(segments[-1].start + segments[-1].duration) if segments else 0
    return Chunk(
        index=0,
        start_seconds=0,
        end_seconds=end,
        text=text,
        markers=markers,
        tokens=estimate_tokens(text),
    )


def snap_to_marker(seconds: int, markers: list[int]) -> int:
    """Closest marker to `seconds` (the LLM may return a value that is not a marker)."""
    if not markers:
        return 0
    return min(markers, key=lambda m: abs(m - seconds))
