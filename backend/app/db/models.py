"""SQLAlchemy models (docs/architecture.md, section 3).

The same models work on MySQL 8 (development and production) and on SQLite
(fast tests): the only differences are handled by `with_variant` below.
Datetimes are stored in UTC without a time zone.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# SQLite only auto-increments an INTEGER PRIMARY KEY, not a BIGINT one.
BigIntPK = BigInteger().with_variant(Integer, "sqlite")

# MySQL DATETIME keeps whole seconds by default: two history entries in the same
# second would have no order. DATETIME(6) keeps microseconds.
Timestamp = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")

# Predictable constraint names, so Alembic migrations can refer to them.
NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Profile picture: the file name in DATA_DIR/avatars (random, so a new picture is a new URL)
    avatar_file: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)


class Session(Base):
    """Login session: the CLI keeps the token in a file, the web (Phase 6) in a cookie.

    Only the SHA-256 of the token is stored: a copy of the database does not
    give access to the accounts.
    """

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)

    user: Mapped[User] = relationship()


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    youtube_id: Mapped[str] = mapped_column(CHAR(11), unique=True)
    title: Mapped[str | None] = mapped_column(String(500))
    channel: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    published_at: Mapped[str | None] = mapped_column(String(32))  # as given by YouTube
    thumbnail_url: Mapped[str | None] = mapped_column(String(500))
    fetched_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)


class TranscriptRow(Base):
    __tablename__ = "transcripts"
    __table_args__ = (UniqueConstraint("video_id", "language_code", "is_generated"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(String(16))
    is_generated: Mapped[bool] = mapped_column(Boolean)
    segments: Mapped[list] = mapped_column(JSON)  # [{start, duration, text}]
    fetched_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)

    video: Mapped[Video] = relationship()


class ReportRow(Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("video_id", "language", "prompt_version"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(CHAR(2))
    prompt_version: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(64))
    report: Mapped[dict] = mapped_column(JSON)  # canonical JSON report
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)

    video: Mapped[Video] = relationship()


class Project(Base):
    """A folder of the user's reports (TODO item 7), like the projects of the Claude app."""

    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)


class UserReport(Base):
    """One history entry per (user, report): asking again updates `requested_at`.

    The name the user gave the video and its project belong to the entry, not to the
    shared cached report (TODO item 7).
    """

    __tablename__ = "user_reports"
    __table_args__ = (
        UniqueConstraint("user_id", "report_id"),
        Index("ix_user_reports_user_id_requested_at", "user_id", "requested_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    requested_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    custom_title: Mapped[str | None] = mapped_column(String(200))  # None: the video title
    # Deleting a project keeps its reports in the history, outside any project.
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )

    report: Mapped[ReportRow] = relationship()


JOB_STATUSES = ("queued", "running", "done", "error")


def new_job_id() -> str:
    return str(uuid.uuid4())


class AnalysisJob(Base):
    """A web analysis running in the background (Phase 6); the browser polls its status.

    Reports taken from the cache do not create a job. `youtube_id` and `language`
    are kept as values, not as a foreign key: the video row does not exist yet
    when the job is created.
    """

    __tablename__ = "analysis_jobs"
    __table_args__ = (
        Index("ix_analysis_jobs_user_id_created_at", "user_id", "created_at"),
        Index("ix_analysis_jobs_youtube_id_language_status", "youtube_id", "language", "status"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_job_id)  # UUID4
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    youtube_id: Mapped[str] = mapped_column(CHAR(11))
    language: Mapped[str] = mapped_column(CHAR(2))
    status: Mapped[str] = mapped_column(String(16), default="queued")  # JOB_STATUSES
    error_code: Mapped[str | None] = mapped_column(String(32))
    # SET NULL: deleting a report must not delete the record that a job ran.
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)


# --- Log of analyses and LLM calls (TODO item 1, app/services/llm_log.py) ----------

# Prompts hold the transcript: MySQL TEXT stops at 64 KB, MEDIUMTEXT at 16 MB.
LongText = Text().with_variant(mysql.MEDIUMTEXT(), "mysql")

RUN_STATUSES = ("running", "done", "cached", "error")
CALL_STATUSES = ("ok", "rejected", "incomplete", "refused", "api_error")


class AnalysisRun(Base):
    """One request to analyze a video, from the CLI or the web, cache hits included.

    The totals (`calls`, tokens, `cost_usd`) are the sums of the run's `llm_calls`,
    rejected and failed attempts included: the real spending, kept up to date at
    every call. Video data are copies: the `videos` row may not exist (early errors).
    """

    __tablename__ = "analysis_runs"
    __table_args__ = (
        Index("ix_analysis_runs_user_id_started_at", "user_id", "started_at"),
        Index("ix_analysis_runs_youtube_id_language", "youtube_id", "language"),
        Index("ix_analysis_runs_status_started_at", "status", "started_at"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_job_id)  # UUID4
    source: Mapped[str] = mapped_column(String(8))  # cli | web
    # SET NULL: the spending stays counted if a user, job or report is deleted.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    job_id: Mapped[str | None] = mapped_column(
        ForeignKey("analysis_jobs.id", ondelete="SET NULL"), index=True
    )
    youtube_id: Mapped[str | None] = mapped_column(CHAR(11))  # None: the link was not valid
    video_title: Mapped[str | None] = mapped_column(String(500))
    video_duration_seconds: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(CHAR(2))
    prompt_version: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(64))
    reasoning_effort: Mapped[str | None] = mapped_column(String(16))
    app_version: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="running")  # RUN_STATUSES
    error_code: Mapped[str | None] = mapped_column(String(32))
    error_detail: Mapped[str | None] = mapped_column(Text)
    path: Mapped[str | None] = mapped_column(String(16))  # single | map_reduce
    chunks: Mapped[int | None] = mapped_column(Integer)
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), index=True
    )
    calls: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), default=Decimal(0))
    started_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(Timestamp)
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class LlmCall(Base):
    """One request sent to the model: numbers only, the texts are in `llm_call_payloads`."""

    __tablename__ = "llm_calls"
    __table_args__ = (Index("ix_llm_calls_run_id_seq", "run_id", "seq"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    # None: a call outside an analysis (manual test of app/utils/call_llm.py).
    run_id: Mapped[str | None] = mapped_column(ForeignKey("analysis_runs.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)  # order in the run, from 1
    step: Mapped[str] = mapped_column(String(32))  # summarize_whole, map, combine, ...
    chunk_index: Mapped[int | None] = mapped_column(Integer)
    attempt: Mapped[int] = mapped_column(Integer)  # from 1, per (run, step, chunk)
    model: Mapped[str] = mapped_column(String(64))
    response_model: Mapped[str | None] = mapped_column(String(64))  # dated snapshot
    reasoning_effort: Mapped[str | None] = mapped_column(String(16))
    max_output_tokens: Mapped[int] = mapped_column(Integer)
    output_schema: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))  # CALL_STATUSES
    error: Mapped[str | None] = mapped_column(Text)
    response_id: Mapped[str | None] = mapped_column(String(128))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached_input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)  # reasoning included
    reasoning_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    started_at: Mapped[datetime] = mapped_column(Timestamp, index=True)
    finished_at: Mapped[datetime] = mapped_column(Timestamp)
    duration_ms: Mapped[int] = mapped_column(Integer)


class LlmCallPayload(Base):
    """Texts of one call; deleted after LLM_LOG_PAYLOAD_DAYS, the numbers stay."""

    __tablename__ = "llm_call_payloads"

    call_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("llm_calls.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    system_prompt: Mapped[str | None] = mapped_column(LongText)
    user_prompt: Mapped[str] = mapped_column(LongText)
    response_text: Mapped[str | None] = mapped_column(LongText)  # None: no answer (API error)
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
