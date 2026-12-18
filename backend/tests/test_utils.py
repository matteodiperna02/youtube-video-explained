"""Pure utilities: URL parsing, timestamps, markers, language check, rendering."""

import itertools

import pytest
from youtube_transcript_api import IpBlocked, TranscriptsDisabled, VideoUnavailable

from app.core.errors import AnalysisError
from app.core.schemas import Segment
from app.utils import youtube
from app.utils.chunking import (
    chunk_transcript,
    format_for_llm,
    format_timestamp,
    single_chunk,
    snap_to_marker,
)
from app.utils.language import foreign_script_words, has_foreign_script
from app.utils.youtube import parse_video_url
from tests.conftest import make_transcript

ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={ID}",
        f"https://www.youtube.com/watch?feature=share&v={ID}&t=42s",
        f"https://m.youtube.com/watch?v={ID}",
        f"https://music.youtube.com/watch?v={ID}",
        f"https://youtu.be/{ID}?si=abc",
        f"https://www.youtube.com/shorts/{ID}",
        f"https://www.youtube.com/live/{ID}",
        f"https://www.youtube.com/embed/{ID}",
        f"https://www.youtube-nocookie.com/embed/{ID}",
        f"youtube.com/watch?v={ID}",
        ID,
    ],
)
def test_parse_valid_urls(url):
    assert parse_video_url(url) == ID


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("https://example.com/abcdefghijk", "invalid_url"),
        (f"https://vimeo.com/watch?v={ID}", "invalid_url"),
        ("https://www.youtube.com/watch?v=short", "invalid_url"),
        ("https://www.youtube.com/", "invalid_url"),
        ("", "invalid_url"),
        ("https://www.youtube.com/playlist?list=PLxxxxxxxxx", "unsupported_url"),
        ("https://www.youtube.com/@channelname", "unsupported_url"),
    ],
)
def test_parse_rejected_urls(url, code):
    with pytest.raises(AnalysisError) as exc:
        parse_video_url(url)
    assert exc.value.code == code


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (IpBlocked(ID), "youtube_blocked"),
        (VideoUnavailable(ID), "video_not_found"),
        (TranscriptsDisabled(ID), "no_transcript"),
    ],
)
def test_transcript_errors_are_mapped(monkeypatch, error, code):
    def raising_list(self, video_id):
        raise error

    monkeypatch.setattr(youtube.YouTubeTranscriptApi, "list", raising_list)
    with pytest.raises(AnalysisError) as exc:
        youtube.fetch_transcript(ID)
    assert exc.value.code == code
    assert not exc.value.retryable


@pytest.mark.parametrize(
    ("seconds", "text"), [(0, "0:00"), (65, "1:05"), (754.9, "12:34"), (6125, "1:42:05")]
)
def test_format_timestamp(seconds, text):
    assert format_timestamp(seconds) == text


def test_format_for_llm_puts_a_marker_every_30_seconds():
    segments = [Segment(start=t, duration=5, text=f"t{t}\nline") for t in range(0, 70, 5)]
    text, markers = format_for_llm(segments)
    assert markers == [0, 30, 60]
    assert text.splitlines()[1].startswith("[0:30] t30 line")
    assert "\n" not in text.splitlines()[0]


def test_single_chunk_and_snap():
    segments = [Segment(start=t, duration=5, text="word " * 10) for t in range(0, 600, 5)]
    chunk = single_chunk(segments)
    assert (chunk.start_seconds, chunk.end_seconds) == (0, 600)
    assert chunk.tokens > 0
    assert snap_to_marker(44, chunk.markers) == 30
    assert snap_to_marker(46, chunk.markers) == 60


def test_foreign_script_detection():
    assert foreign_script_words("encoder e decoder обратно, poi 漢字") == ["обратно,", "漢字"]
    assert not has_foreign_script("Perché è così? Self-attention, naïve, café, 1.48")


class _Track:
    def __init__(self, code, generated):
        self.language_code, self.is_generated = code, generated


def test_pick_prefers_the_spoken_language_over_translations():
    tracks = [_Track("it", False), _Track("en-US", False), _Track("fr", False), _Track("en", True)]
    assert youtube._pick(tracks, ("it", "en")).language_code == "en-US"


def test_pick_uses_auto_generated_when_no_manual_in_spoken_language():
    tracks = [_Track("it", False), _Track("de", True)]
    assert youtube._pick(tracks, ("it", "en")).language_code == "de"


def test_pick_without_auto_generated_prefers_preferred_languages():
    tracks = [_Track("fr", False), _Track("en", False)]
    assert youtube._pick(tracks, ("it", "en")).language_code == "en"


# --- Phase 4: chunk_transcript ----------------------------------------------------------


@pytest.mark.parametrize("minutes", [25, 60, 150, 180])
def test_chunks_respect_limit_overlap_and_cover_everything(minutes):
    segments = make_transcript(minutes).segments
    chunks = chunk_transcript(segments, max_tokens=6000, overlap_seconds=30)

    assert len(chunks) > 1
    assert all(c.tokens <= 6000 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].start_seconds == 0
    assert chunks[-1].end_seconds == minutes * 60
    for prev, nxt in itertools.pairwise(chunks):
        overlap = prev.end_seconds - nxt.start_seconds
        assert 0 < overlap <= 60  # about overlap_seconds, never a gap
    # balanced: no tiny tail chunk
    assert min(c.tokens for c in chunks) > 0.5 * max(c.tokens for c in chunks)
    # every chunk's markers are inside its own range (roadmap 4.5)
    for c in chunks:
        assert all(c.start_seconds <= m <= c.end_seconds for m in c.markers)


def test_short_transcript_is_one_chunk_from_zero():
    chunks = chunk_transcript(make_transcript(10).segments, max_tokens=6000)
    assert len(chunks) == 1 and chunks[0].start_seconds == 0
