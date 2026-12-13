"""Phase 1.4 probe: how YouTube and youtube-transcript-api react to edge cases.

Run:  uv run python experiments/probe_edge_cases.py
Network only, no LLM calls. YouTube blocks the IP (IpBlocked) after a few dozen
transcript requests per hour: run it sparingly.
"""

import re

import requests
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException

VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([0-9A-Za-z_-]{11})")

URLS = [
    "https://www.youtube.com/watch?v=aircAruvnKk",
    "https://youtu.be/aircAruvnKk?si=abc",
    "https://www.youtube.com/shorts/aircAruvnKk",
    "https://www.youtube.com/embed/aircAruvnKk",
    "https://m.youtube.com/watch?v=aircAruvnKk&t=30s",
    "https://www.youtube.com/live/aircAruvnKk",
    "https://www.youtube.com/playlist?list=PLZHQObOWTQDNU6R1_67000Dx_ZCJB-3pi",
    "https://vimeo.com/123",
    "aircAruvnKk",
]

VIDEOS = {
    "aaaaaaaaaaa": "nonexistent id",
    "jNQXAC9IVRw": "first YouTube video (19 s)",
    "jfKfPfyJRdk": "24/7 live stream",
    "aircAruvnKk": "normal video, many subtitle languages",
}


def main():
    for url in URLS:
        match = VIDEO_ID_RE.search(url)
        print(f"URL  {url} -> {match.group(1) if match else None}")

    api = YouTubeTranscriptApi()
    for video_id, label in VIDEOS.items():
        oembed = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
            timeout=10,
        )
        try:
            transcripts = [
                (t.language_code, "auto" if t.is_generated else "manual")
                for t in api.list(video_id)
            ]
            result = f"transcripts={transcripts[:5]}"
        except YouTubeTranscriptApiException as e:  # we want to see the exception type
            result = type(e).__name__
        print(f"VID  {video_id} ({label}): oembed={oembed.status_code} {result}")


if __name__ == "__main__":
    main()
