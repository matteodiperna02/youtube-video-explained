"""Request and response models of the API: they also generate the OpenAPI schema (/docs)."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.db.models import AnalysisJob
from app.db.repositories import HistoryEntry


def as_utc(value: datetime | None) -> datetime | None:
    """The database stores naive UTC datetimes; the API returns them with the offset."""
    return value.replace(tzinfo=UTC) if value is not None else None


class ErrorDetail(BaseModel):
    code: str = Field(examples=["not_authenticated"])
    message: str = Field(examples=["You are not logged in."])


class ErrorOut(BaseModel):
    error: ErrorDetail


# --- Accounts -------------------------------------------------------------------


class Credentials(BaseModel):
    email: str = Field(max_length=254, examples=["ada@example.com"])
    # The length rules (8-128) are checked by the account service; the cap here only
    # stops huge bodies before the (deliberately slow) Argon2 hash.
    password: str = Field(min_length=1, max_length=1024, examples=["correct horse battery"])


class UserOut(BaseModel):
    id: int
    email: str


class CsrfOut(BaseModel):
    csrf_token: str


# --- Analyses -------------------------------------------------------------------


class AnalysisIn(BaseModel):
    url: str = Field(
        max_length=2048,
        description="YouTube video link (watch, youtu.be, shorts, embed, live) or 11-character id.",
        examples=["https://www.youtube.com/watch?v=aircAruvnKk"],
    )
    language: Literal["it", "en"] = Field("it", description="Language of the summary.")


JobStatus = Literal["queued", "running", "done", "error"]


class AnalysisOut(BaseModel):
    """An analysis: a background job, or a report taken straight from the cache."""

    job_id: str | None = Field(description="Poll `GET /api/analyses/{job_id}`. Null if cached.")
    status: JobStatus
    youtube_id: str
    language: Literal["it", "en"]
    from_cache: bool = Field(description="True: the report already existed, no job was needed.")
    report_id: int | None = Field(description="Id in the history, once the report exists.")
    error: ErrorDetail | None = Field(None, description="Set when status is `error`.")
    created_at: datetime | None = None
    updated_at: datetime | None = None
    report: dict | None = Field(
        None, description="Canonical JSON report (video, summary, meta), once done."
    )

    @classmethod
    def from_job(
        cls, job: AnalysisJob, report: dict | None = None, error: ErrorDetail | None = None
    ):
        return cls(
            job_id=job.id,
            status=job.status,
            youtube_id=job.youtube_id,
            language=job.language,
            from_cache=False,
            report_id=job.report_id,
            error=error,
            created_at=as_utc(job.created_at),
            updated_at=as_utc(job.updated_at),
            report=report,
        )


# --- History --------------------------------------------------------------------


class HistoryItemOut(BaseModel):
    report_id: int
    youtube_id: str
    title: str | None
    channel: str | None
    thumbnail_url: str | None
    duration_seconds: int | None
    language: str
    requested_at: datetime
    is_favorite: bool

    @classmethod
    def from_entry(cls, e: HistoryEntry):
        return cls(
            report_id=e.report_id,
            youtube_id=e.youtube_id,
            title=e.title,
            channel=e.channel,
            thumbnail_url=e.thumbnail_url,
            duration_seconds=e.duration_seconds,
            language=e.language,
            requested_at=as_utc(e.requested_at),
            is_favorite=e.is_favorite,
        )


class HistoryOut(BaseModel):
    items: list[HistoryItemOut]


class HealthOut(BaseModel):
    status: Literal["ok"]
    database: Literal["ok"]
