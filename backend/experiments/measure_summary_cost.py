"""Phase 1.3/1.5 measurement: time, tokens and cost of a one-prompt summary.

Run:  uv run python experiments/measure_summary_cost.py <video_id> [<video_id> ...]
Makes one real LLM call per video (cents). Prints usage and writes the summary
to experiments/output/<video_id>.md (ignored by git).
"""

import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from youtube_transcript_api import YouTubeTranscriptApi

load_dotenv(Path(__file__).resolve().parents[2] / ".env")  # .env at the repository root

# gpt-5.4-mini, standard tier, USD per 1M tokens (developers.openai.com, Dec 2026)
PRICE_INPUT, PRICE_OUTPUT = 0.75, 4.50
OUT_DIR = Path(__file__).parent / "output"

PROMPT = """Riassumi in italiano il video YouTube seguente. Formato Markdown:
## Sintesi (3-5 righe)
## Punti chiave (5-7 punti)
## Sezioni (titolo con timestamp [mm:ss] e 2-4 frasi ciascuna)
## Conclusioni
Usa solo informazioni presenti nel transcript.

TRANSCRIPT (con timestamp):
{transcript}"""


def timestamped_transcript(video_id, bucket_seconds=60):
    """Group snippets into one line per `bucket_seconds`, prefixed with [mm:ss]."""
    fetched = YouTubeTranscriptApi().fetch(video_id, languages=["en", "it"])
    buckets = {}
    for s in fetched:
        buckets.setdefault(int(s.start // bucket_seconds), []).append(s.text.replace("\n", " "))
    return "\n".join(
        f"[{k * bucket_seconds // 60:02d}:{k * bucket_seconds % 60:02d}] {' '.join(v)}"
        for k, v in sorted(buckets.items())
    )


def measure(video_id):
    transcript = timestamped_transcript(video_id)
    start = time.time()
    response = OpenAI().responses.create(
        model=os.getenv("LLM_MODEL", "gpt-5.4-mini"),
        input=PROMPT.format(transcript=transcript),
        reasoning={"effort": "low"},
        max_output_tokens=16000,
    )
    seconds = time.time() - start
    u = response.usage
    cost = u.input_tokens / 1e6 * PRICE_INPUT + u.output_tokens / 1e6 * PRICE_OUTPUT
    print(
        f"{video_id}: {seconds:.1f} s | input {u.input_tokens} | output {u.output_tokens} "
        f"(reasoning {u.output_tokens_details.reasoning_tokens}) | ${cost:.4f}"
    )
    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / f"{video_id}.md").write_text(response.output_text)


if __name__ == "__main__":
    for vid in sys.argv[1:] or ["aircAruvnKk"]:
        measure(vid)
