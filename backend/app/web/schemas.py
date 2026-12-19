"""Request and response models of the API: they also generate the OpenAPI schema (/docs)."""

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.progress import Stage
from app.db.models import AnalysisJob
from app.db.repositories import HistoryEntry, ProjectEntry
from app.services.accounts import LoggedUser


def as_utc(value: datetime | None) -> datetime | None:
    """The database stores naive UTC datetimes; the API returns them with the offset."""
    return value.replace(tzinfo=UTC) if value is not None else None


class ErrorDetail(BaseModel):
    code: str = Field(examples=["not_authenticated"])
    message: str = Field(
        examples=["You are not logged in."],
        description="For people: in the language of `Accept-Language` (it, en).",
    )
    field: str | None = Field(
        None,
        examples=["email"],
        description="Form field the problem belongs to (`email`, `password`, "
        "`current_password`, `new_password`, `avatar`), or null.",
    )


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
    avatar_url: str | None = Field(
        None, description="Profile picture (only its owner can load it), or null."
    )

    @classmethod
    def from_user(cls, user: LoggedUser):
        avatar = f"/api/account/avatar/{user.avatar_file}" if user.avatar_file else None
        return cls(id=user.id, email=user.email, avatar_url=avatar)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024, description="8-128 characters.")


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


class QuotaOut(BaseModel):
    daily_limit: int = Field(description="New analyses allowed in 24 hours.")
    remaining_today: int = Field(description="New analyses left in the last 24 hours.")
    max_video_seconds: int = Field(description="Longest video that can be analyzed.")


class ProgressVideoOut(BaseModel):
    title: str
    channel: str | None = None
    duration_seconds: int | None = None


class ProgressStepOut(BaseModel):
    stage: Stage
    started_at: datetime


class ProgressOut(BaseModel):
    """What a running job has really done so far (no estimates)."""

    stage: Stage | None = Field(
        description="Current stage: `metadata` (video details), `transcript`, then "
        "`summarize` (one LLM call) or `map` (one call per chunk) and `combine`, then `save`."
    )
    steps: list[ProgressStepOut] = Field(description="Stages reached, in order, with their start.")
    chunks_total: int | None = Field(description="Chunks of a long video (Map step), else null.")
    chunks_done: int = Field(description="Chunks already summarized and accepted.")
    video: ProgressVideoOut | None = Field(description="Video details, once read.")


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
    progress: ProgressOut | None = Field(
        None, description="Stages of a started job; null while queued or after a restart."
    )

    @classmethod
    def from_job(
        cls,
        job: AnalysisJob,
        report: dict | None = None,
        error: ErrorDetail | None = None,
        progress: dict | None = None,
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
            progress=progress,
        )


# --- History --------------------------------------------------------------------


class HistoryItemOut(BaseModel):
    report_id: int
    youtube_id: str
    title: str | None = Field(description="The name you gave the video, else its title.")
    original_title: str | None = Field(None, description="The title of the video on YouTube.")
    channel: str | None
    thumbnail_url: str | None
    duration_seconds: int | None
    language: str
    requested_at: datetime
    is_favorite: bool
    project_id: int | None = Field(None, description="Project it belongs to, if any.")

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
            original_title=e.original_title,
            project_id=e.project_id,
        )


class HistoryOut(BaseModel):
    items: list[HistoryItemOut]


TITLE_MAX = 200
PROJECT_NAME_MAX = 60


class HistoryPatchIn(BaseModel):
    """Only the fields sent change."""

    title: str | None = Field(
        None,
        description=f"New name, at most {TITLE_MAX} characters; null or empty: the "
        "title of the video again. Only for you: the shared report keeps its title.",
    )
    project_id: int | None = Field(None, description="Project to move it to; null: no project.")


class ProjectIn(BaseModel):
    name: str = Field(description=f"1-{PROJECT_NAME_MAX} characters, unique among yours.")


class ProjectOut(BaseModel):
    id: int
    name: str
    created_at: datetime
    report_count: int = Field(description="Reports in the project.")

    @classmethod
    def from_entry(cls, p: ProjectEntry):
        return cls(
            id=p.id, name=p.name, created_at=as_utc(p.created_at), report_count=p.report_count
        )


class ProjectsOut(BaseModel):
    items: list[ProjectOut]


class LimitsOut(BaseModel):
    daily_limit: int = Field(description="New analyses allowed to each user in 24 hours.")
    max_video_seconds: int = Field(description="Longest video that can be analyzed.")


class HealthOut(BaseModel):
    status: Literal["ok"]
    database: Literal["ok"]


# --- Analytics (TODO item 5) ----------------------------------------------------


class AnalyticsDayOut(BaseModel):
    date: date
    done: int = Field(description="New analyses.")
    cached: int = Field(description="Reports served from the cache.")
    error: int = Field(description="Failed analyses.")


class CountOut(BaseModel):
    key: str = Field(description="Error code or summary language.")
    count: int


class AnalyticsOut(BaseModel):
    """Your analyses in the period, from the analysis log. Numbers only."""

    days: int | None = Field(description="Length of the period; null: since your first analysis.")
    start: date | None = Field(description="First day counted, in your time zone.")
    end: date = Field(description="Last day counted (today, in your time zone).")
    log_enabled: bool = Field(description="False: the analysis log is off (LLM_LOG), no data.")
    first_run_at: datetime | None = Field(description="Your first logged analysis, ever.")
    new: int = Field(description="New analyses (LLM calls made).")
    cached: int = Field(description="Reports served from the cache, at no cost.")
    failed: int
    videos: int = Field(description="Distinct reports obtained (video and language).")
    video_seconds: int = Field(description="Length of those videos.")
    cost_usd: float = Field(description="Real spending: every LLM call, retries and failures.")
    saved_usd: float = Field(description="What the reports served from the cache had cost.")
    input_tokens: int
    output_tokens: int
    avg_seconds: float | None = Field(description="Mean duration of a new analysis.")
    avg_cost_usd: float | None = Field(description="Mean cost of a new analysis.")
    per_day: list[AnalyticsDayOut]
    failures: list[CountOut] = Field(description="Failed analyses by error code, most first.")
    languages: list[CountOut] = Field(description="Reports by summary language, most first.")
