"""Phase 4 live check: a 2.5-3 h synthetic transcript, real LLM, no YouTube requests.

The transcript is built from a public-domain book (Project Gutenberg #5827, Bertrand
Russell, "The Problems of Philosophy") at ~1000 characters per minute of "speech",
one segment every 5 seconds. Metadata are fake and the transcript store is in memory,
so only OpenAI is called (cost: about $0.07-0.08 per run with gpt-5.4-mini).

    curl -sL https://www.gutenberg.org/cache/epub/5827/pg5827.txt -o /tmp/book.txt
    uv run python experiments/long_transcript_run.py /tmp/book.txt --minutes 180 --concurrency 4
"""

import argparse
import asyncio
import logging
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.core import nodes
from app.core.schemas import Segment, Transcript, VideoInfo
from app.db.stores import InMemoryReportStore, InMemoryTranscriptStore
from app.services.analysis import analyze_async

VIDEO_ID = "PhIlOsOpHy1"
CHARS_PER_SEGMENT = 83  # 5 s of speech at ~1000 characters per minute


def build_transcript(book: Path, minutes: int) -> Transcript:
    lines = book.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "CHAPTER I.")
    words = " ".join(lines[start:]).split()
    segments, current, t = [], [], 0
    for word in words:
        current.append(word)
        if sum(len(w) + 1 for w in current) >= CHARS_PER_SEGMENT:
            segments.append(Segment(start=t, duration=5, text=" ".join(current)))
            current, t = [], t + 5
            if t >= minutes * 60:
                break
    return Transcript(video_id=VIDEO_ID, language_code="en", is_generated=False, segments=segments)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("book", type=Path)
    parser.add_argument("--minutes", type=int, default=150)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--lang", default="it")
    parser.add_argument("--out", type=Path, default=Path("experiments/output"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    for name in ("httpx", "httpcore", "openai"):
        logging.getLogger(name).setLevel(logging.WARNING)

    transcript = build_transcript(args.book, args.minutes)
    video = VideoInfo(
        id=VIDEO_ID,
        url=f"https://www.youtube.com/watch?v={VIDEO_ID}",
        title="The Problems of Philosophy (Bertrand Russell) - synthetic lecture",
        channel="Synthetic test",
        thumbnail_url="",
    )
    # No YouTube: fake metadata, transcript already in the store.
    nodes.get_video_metadata = lambda video_id: video.model_copy()

    settings = replace(Settings.from_env(), map_concurrency=args.concurrency)
    t0 = time.perf_counter()
    result = asyncio.run(
        analyze_async(
            f"https://youtu.be/{VIDEO_ID}",
            args.lang,
            "md",
            settings=settings,
            report_store=InMemoryReportStore(),
            transcript_store=InMemoryTranscriptStore([transcript]),
        )
    )
    elapsed = time.perf_counter() - t0

    meta = result.report["meta"]
    sections = result.report["summary"]["sections"]
    print(f"\n{args.minutes} min, {sum(len(s.text) for s in transcript.segments)} chars")
    print(f"concurrency={args.concurrency}  time={elapsed:.1f}s  cost=${meta['cost_usd']}")
    print(f"tokens: {meta['input_tokens']} in + {meta['output_tokens']} out")
    print(f"sections: {len(sections)}, last at {sections[-1]['start_seconds']}s")
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"long_{args.minutes}min_c{args.concurrency}.md"
    out.write_text(result.output, encoding="utf-8")
    print(f"report: {out}")


if __name__ == "__main__":
    main()
