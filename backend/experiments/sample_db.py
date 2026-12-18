"""Sample data for the database documentation (docs/database.md).

    uv run python experiments/sample_db.py seed       # fill yve_test with sample data
    uv run python experiments/sample_db.py snapshot   # first 5 rows of every table, as Markdown

`seed` rebuilds the schema of a database whose name ends in `_test` (default:
TEST_DATABASE_URL) with the Alembic migrations, then writes sample data through
the app's own repositories and account service, so the rows are the ones the app
would write. No YouTube or LLM calls: transcripts and summaries are synthetic.
The development database `yve` is never touched, so its cache stays clean.

`snapshot` only reads: pass `--url "$DATABASE_URL"` to see the real data instead.
The pytest MySQL fixture resets `yve_test`, so seed again after running the tests.
"""

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app.config  # noqa: F401  (loads .env)
from app.core.prompts import PROMPT_VERSION
from app.core.schemas import Report, Segment, Transcript
from app.db.database import make_engine, make_session_factory
from app.db.repositories import (
    JobRepository,
    SqlHistoryStore,
    SqlReportStore,
    SqlTranscriptStore,
    UserRepository,
)
from app.services.accounts import AccountService

# (table, sort column): analysis_jobs has a UUID key, so it is sorted by date.
TABLES = [
    ("users", "id"),
    ("sessions", "id"),
    ("videos", "id"),
    ("transcripts", "id"),
    ("reports", "id"),
    ("user_reports", "id"),
    ("analysis_jobs", "created_at"),
]
MODEL = "gpt-5.4-mini"
PRICE_IN, PRICE_OUT = 0.75, 4.50  # USD per 1M tokens (docs/phases/01-analysis.md)

# Metadata as the reduced oEmbed mode gives it: no description, no publication
# date; the duration comes from the transcript.
VIDEOS = {
    "aircAruvnKk": ("But what is a neural network? | Deep learning chapter 1", "3Blue1Brown", 1120),
    "IHZwWFHWa-w": ("Gradient descent, how neural networks learn | DL2", "3Blue1Brown", 1233),
    "kCc8FmEb1nY": (
        "Let's build GPT: from scratch, in code, spelled out.",
        "Andrej Karpathy",
        6980,
    ),
    "u4ZoJKF_VuA": ("Start with why -- how great leaders inspire action", "TEDx Talks", 1084),
    "dQw4w9WgXcQ": ("Rick Astley - Never Gonna Give You Up (Official Video)", "Rick Astley", 213),
    "jNQXAC9IVRw": ("Me at the zoo", "jawed", 19),
}
# (video, transcript language, auto-generated)
TRANSCRIPTS = [
    ("aircAruvnKk", "en", False),
    ("IHZwWFHWa-w", "en", False),
    ("kCc8FmEb1nY", "en", True),
    ("u4ZoJKF_VuA", "en", False),
    ("dQw4w9WgXcQ", "en", False),
    ("jNQXAC9IVRw", "en", True),
]
# (user, video, summary language): requests in time order. A repeated
# (video, language) reuses the cached report, as the flow does.
REQUESTS = [
    ("alice@example.com", "aircAruvnKk", "it"),
    ("alice@example.com", "kCc8FmEb1nY", "it"),
    ("bob@example.com", "aircAruvnKk", "it"),
    ("bob@example.com", "kCc8FmEb1nY", "en"),
    ("alice@example.com", "dQw4w9WgXcQ", "it"),
    ("carla@example.com", "aircAruvnKk", "en"),
    ("bob@example.com", "jNQXAC9IVRw", "en"),
    ("alice@example.com", "u4ZoJKF_VuA", "en"),
    ("carla@example.com", "IHZwWFHWa-w", "it"),
]
USERS = ["alice@example.com", "bob@example.com", "carla@example.com"]
LOGINS = ["alice@example.com", "bob@example.com", "alice@example.com", "carla@example.com"]
PASSWORD = "sample-password"
# Web jobs that did not produce a report (Phase 6): (user, video, language, error or None).
OTHER_JOBS = [
    ("bob@example.com", "9bZkp7q19f0", "it", "youtube_blocked"),
    ("alice@example.com", "jNQXAC9IVRw", "it", None),  # still queued
]


def default_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        sys.exit("TEST_DATABASE_URL is not set (see .env.example).")
    return url


def make_segments(seconds: int) -> list[Segment]:
    return [
        Segment(start=float(t), duration=5.0, text=f"Synthetic transcript text at second {t}.")
        for t in range(0, max(seconds, 5), 5)
    ]


def make_report(youtube_id: str, language: str, transcript: Transcript) -> dict:
    title, channel, duration = VIDEOS[youtube_id]
    sections = max(1, min(12, duration // 300))
    step = max(duration // sections, 1)
    word = {"it": ("Sezione", "Contenuto di esempio."), "en": ("Section", "Sample content.")}
    name, content = word[language]
    input_tokens = 600 + duration * 3  # about what Phase 1 measured
    output_tokens = 400 + sections * 150
    cost = round((input_tokens * PRICE_IN + output_tokens * PRICE_OUT) / 1e6, 6)
    report = Report.model_validate(
        {
            "video": {
                "id": youtube_id,
                "url": f"https://www.youtube.com/watch?v={youtube_id}",
                "title": title,
                "channel": channel,
                "duration_seconds": duration,
                "thumbnail_url": f"https://i.ytimg.com/vi/{youtube_id}/hqdefault.jpg",
            },
            "summary": {
                "language": language,
                "tldr": f"[sample] {content}",
                "key_points": [f"[sample] {i + 1}" for i in range(5)],
                "sections": [
                    {"title": f"{name} {i + 1}", "start_seconds": i * step, "content": content}
                    for i in range(sections)
                ],
                "conclusions": f"[sample] {content}",
            },
            "meta": {
                "transcript_language": transcript.language_code,
                "transcript_auto_generated": transcript.is_generated,
                "low_speech": duration < 60,
                "metadata_source": "oembed",
                "model": MODEL,
                "prompt_version": PROMPT_VERSION,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost,
                "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            },
        }
    )
    return report.model_dump()


def seed(url: str) -> None:
    if not (make_url(url).database or "").endswith("_test"):
        sys.exit("seed only writes to a database whose name ends in _test.")
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    engine = make_engine(url)
    factory = make_session_factory(engine)
    accounts = AccountService(UserRepository(factory))
    transcripts = SqlTranscriptStore(factory)
    reports = SqlReportStore(factory)
    history = SqlHistoryStore(factory)
    jobs = JobRepository(factory)

    user_ids = {email: accounts.register(email, PASSWORD).id for email in USERS}
    for email in LOGINS:
        accounts.login(email, PASSWORD)

    saved: dict[str, Transcript] = {}
    for youtube_id, lang, generated in TRANSCRIPTS:
        t = Transcript(
            video_id=youtube_id,
            language_code=lang,
            is_generated=generated,
            segments=make_segments(VIDEOS[youtube_id][2]),
        )
        transcripts.save(t)
        saved[youtube_id] = t

    report_ids: dict[tuple[str, str], str] = {}
    for email, youtube_id, lang in REQUESTS:
        key = (youtube_id, lang)
        if key not in report_ids:  # cache miss: a web job runs the flow, which saves a report
            job = jobs.create(user_ids[email], youtube_id, lang)
            jobs.set_running(job.id)
            report_ids[key] = reports.save(
                make_report(youtube_id, lang, saved[youtube_id]), PROMPT_VERSION
            )
            jobs.set_done(job.id, int(report_ids[key]))
        history.add(user_ids[email], report_ids[key])  # cache hit: no job, history only
    for email, youtube_id, lang, error in OTHER_JOBS:
        job = jobs.create(user_ids[email], youtube_id, lang)
        if error:
            jobs.set_running(job.id)
            jobs.set_error(job.id, error)

    engine.dispose()
    print(
        f"Seeded {make_url(url).database}: {len(USERS)} users, {len(LOGINS)} sessions, "
        f"{len(VIDEOS)} videos, {len(TRANSCRIPTS)} transcripts, {len(report_ids)} reports, "
        f"{len(REQUESTS)} history requests, {len(report_ids) + len(OTHER_JOBS)} jobs."
    )


def cell(value, column: str) -> str:
    if value is None:
        return "NULL"
    if column == "segments":
        segs = json.loads(value) if isinstance(value, str) else value
        first = json.dumps(segs[0], ensure_ascii=False) if segs else ""
        return f"`[{first}, …]` ({len(segs)} segments)"
    if column == "report":
        rep = json.loads(value) if isinstance(value, str) else value
        s = rep["summary"]
        return (
            f"`{{video, summary, meta}}`: {len(s['sections'])} sections, "
            f"{len(s['key_points'])} key points, {len(json.dumps(rep))} bytes"
        )
    if isinstance(value, datetime | date):
        return value.isoformat(sep=" ")
    if isinstance(value, Decimal):
        return str(value)
    s = str(value)
    if column in ("password_hash", "token_hash"):
        s = s[:24] + "…"
    elif len(s) > 60:
        s = s[:57] + "…"
    return s.replace("|", "\\|").replace("\n", " ")


def snapshot(url: str) -> None:
    engine = make_engine(url)
    with engine.connect() as conn:
        for table, order in TABLES:
            total = conn.scalar(text(f"SELECT COUNT(*) FROM {table}"))
            result = conn.execute(text(f"SELECT * FROM {table} ORDER BY {order} LIMIT 5"))
            columns = list(result.keys())
            print(f"#### `{table}` ({total} rows)\n")
            print("| " + " | ".join(columns) + " |")
            print("| " + " | ".join("---" for _ in columns) + " |")
            for row in result:
                print(
                    "| " + " | ".join(cell(v, c) for v, c in zip(row, columns, strict=True)) + " |"
                )
            print()
        version = conn.scalar(text("SELECT version_num FROM alembic_version"))
        print(f"#### `alembic_version` (1 row)\n\n| version_num |\n| --- |\n| {version} |")
    engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["seed", "snapshot"])
    parser.add_argument("--url", help="database URL (default: TEST_DATABASE_URL)")
    args = parser.parse_args()
    url = args.url or default_url()
    seed(url) if args.action == "seed" else snapshot(url)


if __name__ == "__main__":
    main()
