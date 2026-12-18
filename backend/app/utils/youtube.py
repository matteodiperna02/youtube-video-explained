"""YouTube utilities: URL parsing, metadata (oEmbed) and transcript.

Every function raises `AnalysisError` with a code from Phase 1's edge cases.
`retryable=True` only for network problems; everything else is definitive.

Metadata: the design chooses the YouTube Data API v3 (description, duration, live
status). Until a key exists (open point) metadata come from oEmbed: title, channel and
thumbnail only; the duration is taken from the transcript.
"""

import re
from urllib.parse import parse_qs, urlparse

import requests
from youtube_transcript_api import (
    AgeRestricted,
    InvalidVideoId,
    IpBlocked,
    NoTranscriptFound,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeRequestFailed,
    YouTubeTranscriptApi,
    YouTubeTranscriptApiException,
)

from app.core.errors import AnalysisError
from app.core.schemas import Segment, Transcript, VideoInfo

VIDEO_ID_RE = re.compile(r"^[0-9A-Za-z_-]{11}$")
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
SHORT_HOSTS = {"youtu.be", "www.youtu.be"}
PATH_PREFIXES = ("shorts", "live", "embed", "v")
TIMEOUT_SECONDS = 10


def parse_video_url(url: str) -> str:
    """Return the 11-character video id of a YouTube video URL (or a bare id)."""
    text = (url or "").strip()
    if VIDEO_ID_RE.match(text):
        return text

    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    query = parse_qs(parsed.query)

    if host in SHORT_HOSTS:
        candidate = parts[0] if parts else ""
    elif host in YOUTUBE_HOSTS:
        if parts and parts[0] == "watch":
            candidate = query.get("v", [""])[0]
        elif len(parts) >= 2 and parts[0] in PATH_PREFIXES:
            candidate = parts[1]
        elif parts and (
            parts[0] == "playlist"
            or parts[0].startswith("@")
            or parts[0] in {"channel", "c", "user"}
        ):
            raise AnalysisError("unsupported_url", detail=url)
        else:
            candidate = ""
    else:
        raise AnalysisError("invalid_url", detail=f"host not allowed: {host or url}")

    if not VIDEO_ID_RE.match(candidate):
        raise AnalysisError("invalid_url", detail=url)
    return candidate


def get_video_metadata(video_id: str) -> VideoInfo:
    """Metadata from YouTube's public oEmbed endpoint (no API key)."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    thumbnail = f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"
    try:
        response = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": url, "format": "json"},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as e:
        raise AnalysisError("youtube_unavailable", retryable=True, detail=str(e)) from e

    if response.status_code in (400, 404):
        raise AnalysisError("video_not_found", detail=f"oEmbed {response.status_code}")
    if response.status_code in (401, 403):
        # Private, or embedding disabled: oEmbed can't tell. Continue with minimal
        # metadata; the transcript request decides whether the video is available.
        return VideoInfo(id=video_id, url=url, title=video_id, thumbnail_url=thumbnail)
    if response.status_code >= 500 or response.status_code == 429:
        raise AnalysisError(
            "youtube_unavailable", retryable=True, detail=f"oEmbed {response.status_code}"
        )
    response.raise_for_status()

    data = response.json()
    return VideoInfo(
        id=video_id,
        url=url,
        title=data.get("title") or video_id,
        channel=data.get("author_name"),
        thumbnail_url=data.get("thumbnail_url") or thumbnail,
    )


def _base(code: str) -> str:
    return code.split("-")[0].lower()


def _pick(transcripts: list, preferred: tuple[str, ...]):
    """Choose the transcript in the language actually spoken in the video.

    YouTube's auto-generated track is in the spoken language, while manual tracks may
    be community translations (3Blue1Brown has manual 'it' subtitles translated from
    English). So: manual track in the spoken language > auto-generated track. Without
    an auto-generated track: manual in a preferred language > any manual > anything.
    """
    generated = [t for t in transcripts if t.is_generated]
    if generated:
        spoken = _base(generated[0].language_code)
        manual = [t for t in transcripts if not t.is_generated and _base(t.language_code) == spoken]
        return manual[0] if manual else generated[0]

    def rank(t):
        base = _base(t.language_code)
        lang_rank = preferred.index(base) if base in preferred else 99
        return (lang_rank == 99, t.is_generated, lang_rank)

    return min(transcripts, key=rank)


def fetch_transcript(video_id: str, preferred: tuple[str, ...] = ("it", "en")) -> Transcript:
    """Download the transcript (one listing + one download request)."""
    api = YouTubeTranscriptApi()
    try:
        available = list(api.list(video_id))
        if not available:
            raise AnalysisError("no_transcript", detail="empty transcript list")
        chosen = _pick(available, preferred)
        fetched = chosen.fetch()
    except (IpBlocked, RequestBlocked, PoTokenRequired) as e:
        raise AnalysisError("youtube_blocked", detail=type(e).__name__) from e
    except (VideoUnavailable, InvalidVideoId) as e:
        raise AnalysisError("video_not_found", detail=type(e).__name__) from e
    except VideoUnplayable as e:
        raise AnalysisError("video_unplayable", detail=type(e).__name__) from e
    except AgeRestricted as e:
        raise AnalysisError("age_restricted", detail=type(e).__name__) from e
    except (TranscriptsDisabled, NoTranscriptFound) as e:
        raise AnalysisError("no_transcript", detail=type(e).__name__) from e
    except YouTubeRequestFailed as e:
        raise AnalysisError("youtube_unavailable", retryable=True, detail=str(e)) from e
    except YouTubeTranscriptApiException as e:
        raise AnalysisError("youtube_unavailable", detail=type(e).__name__) from e
    except requests.RequestException as e:
        raise AnalysisError("youtube_unavailable", retryable=True, detail=str(e)) from e

    return Transcript(
        video_id=video_id,
        language_code=fetched.language_code,
        is_generated=fetched.is_generated,
        segments=[Segment(start=s.start, duration=s.duration, text=s.text) for s in fetched],
    )
