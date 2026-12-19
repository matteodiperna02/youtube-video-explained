"""Chooses the persistence: MySQL when DATABASE_URL is set, otherwise the Phase 3 files.

The engine is created once per URL and shared by CLI commands, the web app (Phase 6)
and every store.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db.database import make_engine, make_session_factory
from app.db.repositories import (
    HistoryRepository,
    JobRepository,
    ProjectRepository,
    SqlHistoryStore,
    SqlLlmLog,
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
from app.services.llm_log import CompositeLlmLog, LlmLog, MarkdownLlmLog


@dataclass
class Backend:
    report_store: ReportStore
    transcript_store: TranscriptStore
    history_store: HistoryStore | None = None  # used by the flow
    history: HistoryRepository | None = None  # used by the `history` and `show` commands
    projects: ProjectRepository | None = None  # folders of reports (TODO item 7)
    users: UserRepository | None = None
    jobs: JobRepository | None = None  # web analyses in the background (Phase 6)
    factory: sessionmaker[Session] | None = None  # None with the file stores
    llm_log: LlmLog | None = None  # log of analyses and LLM calls; None = off (LLM_LOG)

    @property
    def has_accounts(self) -> bool:
        return self.users is not None


@lru_cache
def _session_factory(url: str) -> sessionmaker[Session]:
    return make_session_factory(make_engine(url))


def _log(*logs: LlmLog) -> LlmLog | None:
    return logs[0] if len(logs) == 1 else CompositeLlmLog(*logs) if logs else None


def sql_backend(
    factory: sessionmaker[Session],
    *,
    llm_log: bool = True,
    llm_log_payloads: bool = True,
    logs_dir: Path | None = None,
) -> Backend:
    """With `logs_dir`, every analysis is also a Markdown file there (TODO item 1)."""
    logs = []
    if llm_log:
        logs.append(SqlLlmLog(factory, payloads=llm_log_payloads))
        if logs_dir is not None:
            logs.append(MarkdownLlmLog(logs_dir, payloads=llm_log_payloads))
    return Backend(
        report_store=SqlReportStore(factory),
        transcript_store=SqlTranscriptStore(factory),
        history_store=SqlHistoryStore(factory),
        history=HistoryRepository(factory),
        projects=ProjectRepository(factory),
        users=UserRepository(factory),
        jobs=JobRepository(factory),
        factory=factory,
        llm_log=_log(*logs),
    )


def open_backend(settings: Settings) -> Backend:
    if settings.database_url:
        return sql_backend(
            _session_factory(settings.database_url),
            llm_log=settings.llm_log,
            llm_log_payloads=settings.llm_log_payloads,
            logs_dir=settings.logs_dir,
        )
    return Backend(
        report_store=FileReportStore(settings.data_dir),
        transcript_store=FileTranscriptStore(settings.data_dir),
        # Without MySQL the log is only the Markdown files.
        llm_log=MarkdownLlmLog(settings.logs_dir, payloads=settings.llm_log_payloads)
        if settings.llm_log and settings.logs_dir is not None
        else None,
    )
