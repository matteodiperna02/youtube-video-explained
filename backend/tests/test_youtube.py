"""YouTube utilities without network (Phase 8.1): oEmbed metadata, transcript download
and error mapping, plus the file stores used without a database."""

from types import SimpleNamespace

import pytest
import requests
from youtube_transcript_api import (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    PoTokenRequired,
    RequestBlocked,
    VideoUnplayable,
    YouTubeRequestFailed,
    YouTubeTranscriptApiException,
)

from app.core.errors import AnalysisError
from app.db.stores import FileReportStore, FileTranscriptStore
from app.utils import youtube
from tests.conftest import make_transcript

ID = "dQw4w9WgXcQ"


# --- Metadata (oEmbed) ------------------------------------------------------------------


class Reply:
    def __init__(self, status: int, data: dict | None = None):
        self.status_code = status
        self.data = data or {}

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def oembed(monkeypatch, reply):
    seen = {}

    def get(url, params, timeout):
        seen.update(url=url, params=params, timeout=timeout)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(youtube.requests, "get", get)
    return seen


def test_metadata_from_oembed(monkeypatch):
    seen = oembed(
        monkeypatch,
        Reply(200, {"title": "A title", "author_name": "A channel", "thumbnail_url": "https://t"}),
    )
    video = youtube.get_video_metadata(ID)
    assert (video.id, video.title, video.channel, video.thumbnail_url) == (
        ID,
        "A title",
        "A channel",
        "https://t",
    )
    assert video.url == f"https://www.youtube.com/watch?v={ID}"
    assert seen["url"] == "https://www.youtube.com/oembed"
    assert seen["params"] == {"url": video.url, "format": "json"}
    assert seen["timeout"] > 0


def test_metadata_without_title_or_thumbnail_uses_defaults(monkeypatch):
    oembed(monkeypatch, Reply(200, {}))
    video = youtube.get_video_metadata(ID)
    assert video.title == ID and video.channel is None
    assert video.thumbnail_url == f"https://img.youtube.com/vi/{ID}/hqdefault.jpg"


@pytest.mark.parametrize("status", [401, 403])
def test_private_or_not_embeddable_continues_with_minimal_metadata(monkeypatch, status):
    oembed(monkeypatch, Reply(status))
    video = youtube.get_video_metadata(ID)
    assert video.title == ID  # the transcript request decides if the video exists


@pytest.mark.parametrize(
    ("reply", "code", "retryable"),
    [
        (Reply(404), "video_not_found", False),
        (Reply(400), "video_not_found", False),
        (Reply(429), "youtube_unavailable", True),
        (Reply(503), "youtube_unavailable", True),
        (requests.ConnectionError("down"), "youtube_unavailable", True),
    ],
    ids=["404", "400", "429", "503", "network"],
)
def test_metadata_errors(monkeypatch, reply, code, retryable):
    oembed(monkeypatch, reply)
    with pytest.raises(AnalysisError) as exc:
        youtube.get_video_metadata(ID)
    assert (exc.value.code, exc.value.retryable) == (code, retryable)


def test_unexpected_oembed_status_raises(monkeypatch):
    oembed(monkeypatch, Reply(418))
    with pytest.raises(requests.HTTPError):
        youtube.get_video_metadata(ID)


# --- Transcript -------------------------------------------------------------------------


class Track:
    def __init__(self, code: str, generated: bool, segments=None):
        self.language_code, self.is_generated = code, generated
        self.segments = segments or [
            SimpleNamespace(start=0.0, duration=2.5, text="ciao a tutti"),
            SimpleNamespace(start=2.5, duration=3.0, text="oggi parliamo di veicoli"),
        ]

    def fetch(self):
        return Fetched(self)


class Fetched(list):
    def __init__(self, track: Track):
        super().__init__(track.segments)
        self.language_code, self.is_generated = track.language_code, track.is_generated


def tracks(monkeypatch, listed):
    def list_tracks(self, video_id):
        if isinstance(listed, Exception):
            raise listed
        return listed

    monkeypatch.setattr(youtube.YouTubeTranscriptApi, "list", list_tracks)


def test_transcript_is_downloaded_in_the_spoken_language(monkeypatch):
    tracks(monkeypatch, [Track("en", False), Track("it", True)])
    transcript = youtube.fetch_transcript(ID)
    assert (transcript.video_id, transcript.language_code, transcript.is_generated) == (
        ID,
        "it",
        True,
    )
    assert [s.text for s in transcript.segments] == ["ciao a tutti", "oggi parliamo di veicoli"]
    assert transcript.segments[1].start == 2.5


def test_empty_track_list_means_no_transcript(monkeypatch):
    tracks(monkeypatch, [])
    with pytest.raises(AnalysisError) as exc:
        youtube.fetch_transcript(ID)
    assert exc.value.code == "no_transcript"


@pytest.mark.parametrize(
    ("error", "code", "retryable"),
    [
        (RequestBlocked(ID), "youtube_blocked", False),
        (PoTokenRequired(ID), "youtube_blocked", False),
        (InvalidVideoId(ID), "video_not_found", False),
        (VideoUnplayable(ID, "Private video", []), "video_unplayable", False),
        (AgeRestricted(ID), "age_restricted", False),
        (NoTranscriptFound(ID, ("it", "en"), []), "no_transcript", False),
        (YouTubeRequestFailed(ID, requests.HTTPError("500")), "youtube_unavailable", True),
        (YouTubeTranscriptApiException("other"), "youtube_unavailable", False),
        (requests.ConnectionError("down"), "youtube_unavailable", True),
    ],
    ids=lambda v: type(v).__name__ if isinstance(v, Exception) else str(v),
)
def test_every_transcript_error_has_its_code(monkeypatch, error, code, retryable):
    tracks(monkeypatch, error)
    with pytest.raises(AnalysisError) as exc:
        youtube.fetch_transcript(ID)
    assert (exc.value.code, exc.value.retryable) == (code, retryable)


# --- File stores (CLI without a database) -----------------------------------------------


def test_file_transcript_store_round_trip(tmp_path):
    store = FileTranscriptStore(tmp_path)
    assert store.get(ID) is None
    transcript = make_transcript(2)
    store.save(transcript)
    assert store.get(ID) == transcript
    assert (tmp_path / "transcripts" / f"{ID}.json").exists()


def test_file_report_store_round_trip(tmp_path):
    store = FileReportStore(tmp_path)
    report = {"video": {"id": ID}, "summary": {"language": "it", "tldr": "Sintesi è qui"}}
    assert store.get(ID, "it", "v2") is None
    key = store.save(report, "v2")
    assert key == f"{ID}_it_v2"
    stored = store.get(ID, "it", "v2")
    assert (stored.id, stored.report) == (key, report)
    assert store.get(ID, "en", "v2") is None and store.get(ID, "it", "v3") is None
    assert "è" in (tmp_path / "reports" / f"{key}.json").read_text(encoding="utf-8")
