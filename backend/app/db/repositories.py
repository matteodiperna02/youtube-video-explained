"""Repository layer on SQLAlchemy (MySQL in development, SQLite in the fast tests).

- `SqlTranscriptStore`, `SqlReportStore`, `SqlHistoryStore`: the stores used by the
  flow nodes, same interface as the file stores (app/db/stores.py).
- `UserRepository`: users and login sessions, used by app/services/accounts.py.
- `HistoryRepository`: what the user reads and changes in the history (RF-11, RF-13).
- `JobRepository`: background analyses started from the web API (Phase 6).
- `SqlLlmLog`: log of every analysis and every LLM call (app/services/llm_log.py).

Every public method opens its own transaction: callers never handle sessions.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import sessionmaker

from app.core.schemas import Segment, Transcript, VideoInfo
from app.db.database import transaction
from app.db.models import (
    AnalysisJob,
    AnalysisRun,
    LlmCall,
    LlmCallPayload,
    Project,
    ReportRow,
    Session,
    TranscriptRow,
    User,
    UserReport,
    Video,
    utcnow,
)
from app.db.stores import StoredReport
from app.services.llm_log import PAYLOAD_KEYS, CallId, CallRecord, RunOutcome, RunStart


def _get_or_create_video(db: DbSession, youtube_id: str) -> Video:
    video = db.scalar(select(Video).where(Video.youtube_id == youtube_id))
    if video is None:
        video = Video(youtube_id=youtube_id)
        db.add(video)
        db.flush()
    return video


def _update_video(video: Video, info: VideoInfo) -> None:
    video.title = info.title[:500]
    video.channel = info.channel
    video.description = info.description
    video.duration_seconds = info.duration_seconds
    video.published_at = info.published_at
    video.thumbnail_url = info.thumbnail_url
    video.fetched_at = utcnow()


class SqlTranscriptStore:
    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def get(self, video_id: str) -> Transcript | None:
        with self.factory() as db:
            row = db.scalar(
                select(TranscriptRow)
                .join(Video)
                .where(Video.youtube_id == video_id)
                .order_by(TranscriptRow.fetched_at.desc(), TranscriptRow.id.desc())
                .limit(1)
            )
            if row is None:
                return None
            return Transcript(
                video_id=video_id,
                language_code=row.language_code,
                is_generated=row.is_generated,
                segments=[Segment(**s) for s in row.segments],
            )

    def save(self, transcript: Transcript) -> None:
        segments = [s.model_dump() for s in transcript.segments]
        with transaction(self.factory) as db:
            # The transcript is fetched before the report: the video row may not exist yet.
            video = _get_or_create_video(db, transcript.video_id)
            row = db.scalar(
                select(TranscriptRow).where(
                    TranscriptRow.video_id == video.id,
                    TranscriptRow.language_code == transcript.language_code,
                    TranscriptRow.is_generated == transcript.is_generated,
                )
            )
            if row is None:
                db.add(
                    TranscriptRow(
                        video_id=video.id,
                        language_code=transcript.language_code,
                        is_generated=transcript.is_generated,
                        segments=segments,
                    )
                )
            else:
                row.segments = segments
                row.fetched_at = utcnow()


class SqlReportStore:
    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def get(self, video_id: str, language: str, prompt_version: str) -> StoredReport | None:
        with self.factory() as db:
            row = db.scalar(
                select(ReportRow)
                .join(Video)
                .where(
                    Video.youtube_id == video_id,
                    ReportRow.language == language,
                    ReportRow.prompt_version == prompt_version,
                )
            )
            return StoredReport(str(row.id), row.report) if row else None

    def save(self, report: dict, prompt_version: str) -> str:
        try:
            return self._save(report, prompt_version)
        except IntegrityError:
            # Another process saved the same report in the meantime: overwrite it.
            return self._save(report, prompt_version)

    def _save(self, report: dict, prompt_version: str) -> str:
        info = VideoInfo.model_validate(report["video"])
        meta = report["meta"]
        cost = meta.get("cost_usd")
        with transaction(self.factory) as db:
            video = _get_or_create_video(db, info.id)
            _update_video(video, info)
            row = db.scalar(
                select(ReportRow).where(
                    ReportRow.video_id == video.id,
                    ReportRow.language == report["summary"]["language"],
                    ReportRow.prompt_version == prompt_version,
                )
            )
            if row is None:
                row = ReportRow(
                    video_id=video.id,
                    language=report["summary"]["language"],
                    prompt_version=prompt_version,
                )
                db.add(row)
            row.model = meta["model"]
            row.report = report
            row.input_tokens = meta.get("input_tokens", 0)
            row.output_tokens = meta.get("output_tokens", 0)
            row.cost_usd = None if cost is None else Decimal(str(cost))
            db.flush()
            return str(row.id)


# --- History -----------------------------------------------------------------


@dataclass
class HistoryEntry:
    report_id: int
    youtube_id: str
    title: str | None  # the name the user gave, else the video title
    channel: str | None
    thumbnail_url: str | None
    duration_seconds: int | None
    language: str
    requested_at: datetime
    is_favorite: bool
    original_title: str | None = None  # the video title on YouTube
    project_id: int | None = None


UNCHANGED = object()  # `update` argument not given


@dataclass
class ProjectEntry:
    id: int
    name: str
    created_at: datetime
    report_count: int


class ProjectNameTaken(Exception):
    """The user already has a project with this name."""


def _like(search: str) -> str:
    """LIKE pattern for `search`: wildcards escaped, so "100%" does not match everything."""
    pattern = search.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{pattern}%"


class SqlHistoryStore:
    """The flow's side of the history: one entry per (user, report)."""

    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def add(self, user_id: int, report_id: str) -> None:
        try:
            self._add(user_id, int(report_id))
        except IntegrityError:  # same entry added concurrently: just refresh the date
            self._add(user_id, int(report_id))

    def _add(self, user_id: int, report_id: int) -> None:
        with transaction(self.factory) as db:
            entry = db.scalar(
                select(UserReport).where(
                    UserReport.user_id == user_id, UserReport.report_id == report_id
                )
            )
            if entry is None:
                db.add(UserReport(user_id=user_id, report_id=report_id))
            else:
                entry.requested_at = utcnow()


class HistoryRepository:
    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def _query(self, user_id: int):
        return (
            select(UserReport, ReportRow, Video)
            .join(ReportRow, UserReport.report_id == ReportRow.id)
            .join(Video, ReportRow.video_id == Video.id)
            .where(UserReport.user_id == user_id)
        )

    @staticmethod
    def _entry(entry: UserReport, report: ReportRow, video: Video) -> HistoryEntry:
        return HistoryEntry(
            report_id=report.id,
            youtube_id=video.youtube_id,
            title=entry.custom_title or video.title,
            channel=video.channel,
            thumbnail_url=video.thumbnail_url,
            duration_seconds=video.duration_seconds,
            language=report.language,
            requested_at=entry.requested_at,
            is_favorite=entry.is_favorite,
            original_title=video.title,
            project_id=entry.project_id,
        )

    def list(
        self,
        user_id: int,
        search: str | None = None,
        limit: int = 50,
        project_id: int | None = None,
    ) -> list[HistoryEntry]:
        """Most recent first; `search` matches the name shown (the one the user gave, or
        the video title), case-insensitive (RF-13); `project_id` keeps one project."""
        query = (
            self._query(user_id)
            .order_by(UserReport.requested_at.desc(), UserReport.id.desc())
            .limit(limit)
        )
        if search:
            shown = func.coalesce(UserReport.custom_title, Video.title)
            query = query.where(func.lower(shown).like(_like(search), escape="\\"))
        if project_id is not None:
            query = query.where(UserReport.project_id == project_id)
        with self.factory() as db:
            return [self._entry(*row) for row in db.execute(query)]

    def get(self, user_id: int, report_id: int) -> HistoryEntry | None:
        """One entry of the user's history."""
        with self.factory() as db:
            row = db.execute(self._query(user_id).where(ReportRow.id == report_id)).first()
            return self._entry(*row) if row else None

    def update(
        self, user_id: int, report_id: int, *, title=UNCHANGED, project_id=UNCHANGED
    ) -> HistoryEntry | None:
        """Renames the entry (`title` None or empty: back to the video title) and/or moves
        it to a project of the user (`project_id` None: out of any project). None if the
        entry, or the project, is not the user's."""
        with transaction(self.factory) as db:
            entry = db.scalar(
                select(UserReport).where(
                    UserReport.user_id == user_id, UserReport.report_id == report_id
                )
            )
            if entry is None:
                return None
            if title is not UNCHANGED:
                entry.custom_title = (title or "").strip() or None
            if project_id is not UNCHANGED:
                if project_id is not None and not _owns_project(db, user_id, project_id):
                    return None
                entry.project_id = project_id
        return self.get(user_id, report_id)

    def get_report(self, user_id: int, report_id: int) -> dict | None:
        """The saved report, only if it is in this user's history."""
        with self.factory() as db:
            return db.scalar(
                select(ReportRow.report)
                .join(UserReport, UserReport.report_id == ReportRow.id)
                .where(UserReport.user_id == user_id, ReportRow.id == report_id)
            )

    def remove(self, user_id: int, report_id: int) -> bool:
        """Removes the history entry (with its name and project), not the cached report
        (RF-13)."""
        with transaction(self.factory) as db:
            result = db.execute(
                delete(UserReport).where(
                    UserReport.user_id == user_id, UserReport.report_id == report_id
                )
            )
            return result.rowcount > 0


def _owns_project(db: DbSession, user_id: int, project_id: int) -> bool:
    return (
        db.scalar(select(Project.id).where(Project.id == project_id, Project.user_id == user_id))
        is not None
    )


class ProjectRepository:
    """The user's projects: folders of reports (TODO item 7)."""

    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def list(self, user_id: int) -> list[ProjectEntry]:
        """By name, each with the number of its reports."""
        count = (
            select(func.count(UserReport.id))
            .where(UserReport.project_id == Project.id)
            .correlate(Project)
            .scalar_subquery()
        )
        query = (
            select(Project, count)
            .where(Project.user_id == user_id)
            .order_by(func.lower(Project.name), Project.id)
        )
        with self.factory() as db:
            return [ProjectEntry(p.id, p.name, p.created_at, n or 0) for p, n in db.execute(query)]

    def get(self, user_id: int, project_id: int) -> ProjectEntry | None:
        return next((p for p in self.list(user_id) if p.id == project_id), None)

    def create(self, user_id: int, name: str) -> ProjectEntry:
        """Raises ProjectNameTaken."""
        try:
            with transaction(self.factory) as db:
                self._check_free(db, user_id, name)
                project = Project(user_id=user_id, name=name)
                db.add(project)
                db.flush()
                project_id = project.id
        except IntegrityError as e:  # created at the same time
            raise ProjectNameTaken from e
        return self.get(user_id, project_id)

    def rename(self, user_id: int, project_id: int, name: str) -> ProjectEntry | None:
        """None if not the user's. Raises ProjectNameTaken."""
        try:
            with transaction(self.factory) as db:
                project = db.get(Project, project_id)
                if project is None or project.user_id != user_id:
                    return None
                if project.name != name:
                    self._check_free(db, user_id, name, but=project_id)
                    project.name = name
        except IntegrityError as e:
            raise ProjectNameTaken from e
        return self.get(user_id, project_id)

    def delete(self, user_id: int, project_id: int) -> bool:
        """The reports of the project stay in the history, outside any project."""
        with transaction(self.factory) as db:
            # Done here too: SQLite does not enforce ON DELETE SET NULL by default.
            db.execute(
                update(UserReport)
                .where(UserReport.user_id == user_id, UserReport.project_id == project_id)
                .values(project_id=None)
            )
            result = db.execute(
                delete(Project).where(Project.id == project_id, Project.user_id == user_id)
            )
            return result.rowcount > 0

    @staticmethod
    def _check_free(db: DbSession, user_id: int, name: str, but: int | None = None) -> None:
        """Names are unique per user, ignoring case ("Work" and "work" are the same)."""
        query = select(Project.id).where(
            Project.user_id == user_id, func.lower(Project.name) == name.lower()
        )
        if but is not None:
            query = query.where(Project.id != but)
        if db.scalar(query) is not None:
            raise ProjectNameTaken


# --- Users and sessions -------------------------------------------------------


class UserRepository:
    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def create(self, email: str, password_hash: str) -> User:
        """Raises IntegrityError if the email is already registered."""
        with transaction(self.factory) as db:
            user = User(email=email, password_hash=password_hash)
            db.add(user)
            db.flush()
            return user

    def get_by_email(self, email: str) -> User | None:
        with self.factory() as db:
            return db.scalar(select(User).where(User.email == email))

    def update_password_hash(self, user_id: int, password_hash: str) -> None:
        with transaction(self.factory) as db:
            db.get(User, user_id).password_hash = password_hash

    def get(self, user_id: int) -> User | None:
        with self.factory() as db:
            return db.get(User, user_id)

    def set_avatar(self, user_id: int, avatar_file: str | None) -> str | None:
        """Sets the profile picture and returns the previous file name, to delete it."""
        with transaction(self.factory) as db:
            user = db.get(User, user_id)
            old, user.avatar_file = user.avatar_file, avatar_file
            return old

    def delete_other_sessions(self, user_id: int, keep_token_hash: str | None) -> int:
        """Logs the user out everywhere else (after a password change)."""
        query = delete(Session).where(Session.user_id == user_id)
        if keep_token_hash:
            query = query.where(Session.token_hash != keep_token_hash)
        with transaction(self.factory) as db:
            return db.execute(query).rowcount

    def create_session(self, user_id: int, token_hash: str, expires_at: datetime) -> None:
        with transaction(self.factory) as db:
            # Expired sessions are cleaned up at every login: no scheduled job needed.
            db.execute(delete(Session).where(Session.expires_at < utcnow()))
            db.add(Session(user_id=user_id, token_hash=token_hash, expires_at=expires_at))

    def user_for_session(self, token_hash: str) -> User | None:
        with self.factory() as db:
            return db.scalar(
                select(User)
                .join(Session, Session.user_id == User.id)
                .where(Session.token_hash == token_hash, Session.expires_at > utcnow())
            )

    def delete_session(self, token_hash: str) -> None:
        with transaction(self.factory) as db:
            db.execute(delete(Session).where(Session.token_hash == token_hash))


# --- Analysis jobs (Phase 6) ----------------------------------------------------

ACTIVE_STATUSES = ("queued", "running")


class JobRepository:
    def __init__(self, factory: sessionmaker[DbSession]):
        self.factory = factory

    def create(self, user_id: int, youtube_id: str, language: str) -> AnalysisJob:
        with transaction(self.factory) as db:
            job = AnalysisJob(user_id=user_id, youtube_id=youtube_id, language=language)
            db.add(job)
            db.flush()
            return job

    def get(self, job_id: str, user_id: int | None = None) -> AnalysisJob | None:
        """With `user_id`, only that user's job: a job id from someone else is not found."""
        query = select(AnalysisJob).where(AnalysisJob.id == job_id)
        if user_id is not None:
            query = query.where(AnalysisJob.user_id == user_id)
        with self.factory() as db:
            return db.scalar(query)

    def find_active(self, user_id: int, youtube_id: str, language: str) -> AnalysisJob | None:
        """The user's queued or running job for the same video and language, if any."""
        with self.factory() as db:
            return db.scalar(
                select(AnalysisJob)
                .where(
                    AnalysisJob.youtube_id == youtube_id,
                    AnalysisJob.language == language,
                    AnalysisJob.status.in_(ACTIVE_STATUSES),
                    AnalysisJob.user_id == user_id,
                )
                .order_by(AnalysisJob.created_at.desc())
                .limit(1)
            )

    def count_since(self, user_id: int, since: datetime) -> int:
        """Jobs the user created after `since` (daily limit, RNF-7)."""
        with self.factory() as db:
            return db.scalar(
                select(func.count())
                .select_from(AnalysisJob)
                .where(AnalysisJob.user_id == user_id, AnalysisJob.created_at >= since)
            )

    def set_running(self, job_id: str) -> None:
        self._update(job_id, status="running")

    def set_done(self, job_id: str, report_id: int) -> None:
        self._update(job_id, status="done", report_id=report_id, error_code=None)

    def set_error(self, job_id: str, error_code: str) -> None:
        self._update(job_id, status="error", error_code=error_code)

    def fail_unfinished(self, error_code: str) -> int:
        """At startup: jobs left queued or running by a stopped server will never end."""
        with transaction(self.factory) as db:
            result = db.execute(
                update(AnalysisJob)
                .where(AnalysisJob.status.in_(ACTIVE_STATUSES))
                .values(status="error", error_code=error_code, updated_at=utcnow())
            )
            return result.rowcount

    def _update(self, job_id: str, **values) -> None:
        with transaction(self.factory) as db:
            db.execute(
                update(AnalysisJob)
                .where(AnalysisJob.id == job_id)
                .values(**values, updated_at=utcnow())
            )


# --- Log of analyses and LLM calls (TODO item 1) -------------------------------------


def _decimal(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _int_or_none(value: str | None) -> int | None:
    return int(value) if value is not None and str(value).isdigit() else None


def _row_dict(row) -> dict:
    data = {c.key: getattr(row, c.key) for c in row.__table__.columns}
    if data.get("cost_usd") is not None:
        data["cost_usd"] = float(data["cost_usd"])
    return data


class SqlLlmLog:
    """`analysis_runs`, `llm_calls`, `llm_call_payloads`. Errors are caught by the
    callers in app/services/llm_log.py: here they are simply raised."""

    def __init__(self, factory: sessionmaker[DbSession], payloads: bool = True):
        self.factory = factory
        self.payloads = payloads

    def start_run(self, run_id: str, start: RunStart) -> None:
        with transaction(self.factory) as db:
            db.add(AnalysisRun(id=run_id, status="running", **vars(start)))

    def finish_run(self, run_id: str, outcome: RunOutcome) -> None:
        values = vars(outcome).copy()
        values["report_id"] = _int_or_none(values["report_id"])
        if values["video_title"]:
            values["video_title"] = values["video_title"][:500]
        if values["youtube_id"] is None:
            del values["youtube_id"]  # keep the one written at the start
        with transaction(self.factory) as db:
            db.execute(update(AnalysisRun).where(AnalysisRun.id == run_id).values(**values))

    def record_call(self, call: CallRecord) -> CallId | None:
        fields = vars(call).copy()
        payload = {k: fields.pop(k) for k in PAYLOAD_KEYS}
        fields["cost_usd"] = _decimal(call.cost_usd)
        with transaction(self.factory) as db:
            row = LlmCall(**fields)
            db.add(row)
            db.flush()
            if self.payloads:
                db.add(LlmCallPayload(call_id=row.id, created_at=call.started_at, **payload))
            if call.run_id is not None:
                # Totals updated in SQL (no read-modify-write): concurrent Map calls and
                # calls that end after the run failed are all counted.
                cost = AnalysisRun.cost_usd
                if call.cost_usd is None:
                    new_cost = None
                else:
                    new_cost = cost + _decimal(call.cost_usd)  # NULL stays NULL
                db.execute(
                    update(AnalysisRun)
                    .where(AnalysisRun.id == call.run_id)
                    .values(
                        calls=AnalysisRun.calls + 1,
                        input_tokens=AnalysisRun.input_tokens + call.input_tokens,
                        output_tokens=AnalysisRun.output_tokens + call.output_tokens,
                        cost_usd=new_cost,
                    )
                )
            return row.id

    def mark_rejected(self, call_id: CallId, reason: str) -> None:
        with transaction(self.factory) as db:
            db.execute(
                update(LlmCall)
                .where(LlmCall.id == int(call_id))
                .values(status="rejected", error=reason)
            )

    def purge_payloads(self, older_than: datetime) -> int:
        with transaction(self.factory) as db:
            result = db.execute(
                delete(LlmCallPayload).where(LlmCallPayload.created_at < older_than)
            )
            return result.rowcount

    def list_runs(
        self, limit: int = 20, status: str | None = None, youtube_id: str | None = None
    ) -> list[dict]:
        query = select(AnalysisRun).order_by(AnalysisRun.started_at.desc()).limit(limit)
        if status:
            query = query.where(AnalysisRun.status == status)
        if youtube_id:
            query = query.where(AnalysisRun.youtube_id == youtube_id)
        with self.factory() as db:
            return [_row_dict(r) for r in db.scalars(query)]

    def get_run(self, run_id: str) -> tuple[dict, list[dict]] | None:
        """`run_id` may be a prefix (the 8 characters shown by `logs`), if unique."""
        pattern = run_id.replace("%", "").replace("_", "") + "%"
        with self.factory() as db:
            runs = db.scalars(select(AnalysisRun).where(AnalysisRun.id.like(pattern)).limit(2))
            runs = list(runs)
            if len(runs) != 1:
                return None
            rows = db.execute(
                select(LlmCall, LlmCallPayload)
                .outerjoin(LlmCallPayload, LlmCallPayload.call_id == LlmCall.id)
                .where(LlmCall.run_id == runs[0].id)
                .order_by(LlmCall.seq)
            )
            calls = []
            for call, payload in rows:
                calls.append(
                    {
                        **_row_dict(call),
                        "payload": {k: getattr(payload, k) for k in PAYLOAD_KEYS}
                        if payload is not None
                        else None,
                    }
                )
            return _row_dict(runs[0]), calls
