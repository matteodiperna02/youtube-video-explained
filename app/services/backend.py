"""Chooses the persistence: MySQL when DATABASE_URL is set, otherwise the Phase 3 files.

The engine is created once per URL and shared by CLI commands, the web app (Phase 6)
and every store.
"""

from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db.database import make_engine, make_session_factory
from app.db.repositories import (
    HistoryRepository,
    JobRepository,
    SqlHistoryStore,
    SqlReportStore,
    SqlTranscriptStore,
    UserRepository,
)
from app.db.stores import (
    FileReportStore,
    FileTranscriptStore,
    HistoryStore,
    ReportStore,
    TranscriptStore,
)


@dataclass
class Backend:
    report_store: ReportStore
    transcript_store: TranscriptStore
    history_store: HistoryStore | None = None  # used by the flow
    history: HistoryRepository | None = None  # used by the `history` and `show` commands
    users: UserRepository | None = None
    jobs: JobRepository | None = None  # web analyses in the background (Phase 6)
    factory: sessionmaker[Session] | None = None  # None with the file stores

    @property
    def has_accounts(self) -> bool:
        return self.users is not None


@lru_cache
def _session_factory(url: str) -> sessionmaker[Session]:
    return make_session_factory(make_engine(url))


def sql_backend(factory: sessionmaker[Session]) -> Backend:
    return Backend(
        report_store=SqlReportStore(factory),
        transcript_store=SqlTranscriptStore(factory),
        history_store=SqlHistoryStore(factory),
        history=HistoryRepository(factory),
        users=UserRepository(factory),
        jobs=JobRepository(factory),
        factory=factory,
    )


def open_backend(settings: Settings) -> Backend:
    if settings.database_url:
        return sql_backend(_session_factory(settings.database_url))
    return Backend(
        report_store=FileReportStore(settings.data_dir),
        transcript_store=FileTranscriptStore(settings.data_dir),
    )
