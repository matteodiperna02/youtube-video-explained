"""Shared test helpers: synthetic transcripts and fake external calls (no network)."""

import asyncio
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, make_url
from sqlalchemy.exc import OperationalError

import app.config  # noqa: F401  (loads .env: TEST_DATABASE_URL enables the MySQL tests)
from app.core.schemas import ChunkNotes, Section, Segment, Summary, Transcript, Usage, VideoInfo
from app.db.database import make_engine, make_session_factory
from app.db.models import Base
from app.db.stores import InMemoryReportStore, InMemoryTranscriptStore

ROOT = Path(__file__).resolve().parents[1]

VIDEO_ID = "dQw4w9WgXcQ"


def make_transcript(
    minutes: int = 12, video_id: str = VIDEO_ID, words_per_segment: int = 12, **kw
) -> Transcript:
    """One 5-second segment every 5 seconds, with numbered words."""
    segments = [
        Segment(
            start=float(t),
            duration=5.0,
            text=" ".join(f"word{t}_{i}" for i in range(words_per_segment)),
        )
        for t in range(0, minutes * 60, 5)
    ]
    defaults = {"language_code": "en", "is_generated": False}
    return Transcript(video_id=video_id, segments=segments, **{**defaults, **kw})


def make_video(video_id: str = VIDEO_ID, duration: int | None = None) -> VideoInfo:
    return VideoInfo(
        id=video_id,
        url=f"https://www.youtube.com/watch?v={video_id}",
        title="Test video",
        channel="Test channel",
        duration_seconds=duration,
        thumbnail_url=f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg",
    )


def make_summary(starts=(0, 125, 400), key_points: int = 5, title_suffix: str = "") -> Summary:
    return Summary(
        tldr="Il video spiega un argomento con esempi concreti.",
        key_points=[f"Punto chiave {i}" for i in range(key_points)],
        sections=[
            Section(title=f"Sezione {i}{title_suffix}", start_seconds=s, content="Contenuto.")
            for i, s in enumerate(starts)
        ],
        conclusions="Conclusione del video.",
    )


USAGE = Usage(calls=1, input_tokens=1000, output_tokens=200, cost_usd=0.0016)


class FakeYouTube:
    """Replaces get_video_metadata and fetch_transcript; counts the calls."""

    def __init__(self, transcript=None, metadata=None, transcript_error=None):
        self.transcript = transcript or make_transcript()
        self.metadata = metadata or make_video()
        self.transcript_error = transcript_error
        self.metadata_calls = 0
        self.transcript_calls = 0

    def get_video_metadata(self, video_id):
        self.metadata_calls += 1
        if isinstance(self.metadata, Exception):
            raise self.metadata
        return self.metadata.model_copy()

    def fetch_transcript(self, video_id, preferred=("it", "en")):
        self.transcript_calls += 1
        if self.transcript_error:
            raise self.transcript_error
        return self.transcript


def make_notes(start: int = 0, title: str = "Parte") -> ChunkNotes:
    return ChunkNotes(
        sections=[Section(title=title, start_seconds=start, content="Note sulla parte.")],
        key_facts=["Un fatto concreto."],
    )


class FakeLLM:
    """Replaces call_llm_structured and acall_llm_structured.

    Summary answers (or exceptions) are returned in order from `answers`;
    ChunkNotes answers from `notes` (default: one section at the chunk start).
    """

    def __init__(self, *answers, notes=None, delay: float = 0):
        self.answers = list(answers) or [make_summary()]
        self.notes = list(notes or [])
        self.delay = delay
        self.calls = 0  # Summary calls (whole video or combine)
        self.notes_calls = 0  # ChunkNotes calls (map)
        self.prompts = []
        self.in_flight = 0
        self.max_in_flight = 0

    def __call__(self, prompt, schema, *, system=None, **kwargs):
        self.prompts.append((system, prompt))
        if schema is ChunkNotes:
            self.notes_calls += 1
            if not self.notes:
                return make_notes(), USAGE
            answer = self.notes[min(self.notes_calls, len(self.notes)) - 1]
        else:
            self.calls += 1
            answer = self.answers[min(self.calls, len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer.model_copy(deep=True), USAGE

    async def acall(self, prompt, schema, *, system=None, **kwargs):
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(self.delay)
            return self(prompt, schema, system=system, **kwargs)
        finally:
            self.in_flight -= 1


@pytest.fixture
def stores():
    return InMemoryReportStore(), InMemoryTranscriptStore()


@pytest.fixture
def fake_youtube(monkeypatch):
    def install(**kwargs):
        yt = FakeYouTube(**kwargs)
        monkeypatch.setattr("app.core.nodes.get_video_metadata", yt.get_video_metadata)
        monkeypatch.setattr("app.core.nodes.fetch_transcript", yt.fetch_transcript)
        return yt

    return install


@pytest.fixture
def fake_llm(monkeypatch):
    def install(*answers, **kwargs):
        llm = FakeLLM(*answers, **kwargs)
        monkeypatch.setattr("app.core.nodes.call_llm_structured", llm)
        monkeypatch.setattr("app.core.nodes.acall_llm_structured", llm.acall)
        return llm

    return install


# --- Database -----------------------------------------------------------------
#
# Every test that takes `db` runs twice: on in-memory SQLite (always) and on the
# MySQL of docker compose, if TEST_DATABASE_URL is set and reachable. On MySQL the
# schema comes from the Alembic migrations, so the tests also check them.


def alembic_config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session")
def mysql_engine():
    url = os.getenv("TEST_DATABASE_URL")
    # In CI (REQUIRE_MYSQL=1) a missing MySQL fails the run instead of skipping its tests.
    skip = pytest.fail if os.getenv("REQUIRE_MYSQL") == "1" else pytest.skip
    if not url:
        skip("TEST_DATABASE_URL not set")
    if not (make_url(url).database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must point to a database whose name ends in _test")
    engine = make_engine(url)
    try:
        engine.connect().close()
    except OperationalError:
        skip("MySQL not reachable (docker compose up -d db)")
    cfg = alembic_config(url)
    command.downgrade(cfg, "base")  # start from an empty schema, then apply every migration
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture(params=["sqlite", "mysql"])
def db(request):
    """Session factory on an empty database."""
    if request.param == "sqlite":
        engine = make_engine("sqlite://")
        Base.metadata.create_all(engine)
        yield make_session_factory(engine)
        engine.dispose()
        return
    engine = request.getfixturevalue("mysql_engine")
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(delete(table))
    yield make_session_factory(engine)
