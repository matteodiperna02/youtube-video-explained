"""Analytics of one user (TODO item 5): what their analyses did and cost.

The source is the analysis log (TODO item 1, `analysis_runs`): one row per request,
new (`done`), from the cache (`cached`) or failed (`error`), with the real cost of
its LLM calls. Only numbers leave this module: no prompt, response or error detail
(the log itself stays for the author only).

The rows of one user in a period are few (the daily limit is 20 new analyses), so
they are read once and added up in Python: the days are counted in the user's time
zone, which SQL would need time zone tables for.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AnalysisRun, ReportRow

STATUSES = ("done", "cached", "error")  # `running` rows are not finished: left out


@dataclass
class Day:
    date: date
    done: int = 0
    cached: int = 0
    error: int = 0


@dataclass
class Analytics:
    days: int | None  # None: since the first analysis
    start: date | None  # first day counted (None: no analysis at all)
    end: date
    first_run_at: datetime | None  # the oldest run of the user, ever (the log's start)
    new: int = 0
    cached: int = 0
    failed: int = 0
    videos: int = 0  # distinct (video, language) reports obtained, new or cached
    video_seconds: int = 0  # length of those videos
    cost_usd: Decimal = Decimal(0)  # real spending: every LLM call, retries and failures
    saved_usd: Decimal = Decimal(0)  # what the reports served from the cache had cost
    input_tokens: int = 0
    output_tokens: int = 0
    avg_seconds: float | None = None  # mean duration of a new analysis
    avg_cost_usd: Decimal | None = None  # mean cost of a new analysis
    per_day: list[Day] = field(default_factory=list)
    failures: list[tuple[str, int]] = field(default_factory=list)  # (error code, count)
    languages: list[tuple[str, int]] = field(default_factory=list)  # (summary language, count)


def time_zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name) if name else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def user_analytics(
    factory: sessionmaker[Session],
    user_id: int,
    days: int | None = 30,
    tz: str | None = None,
    now: datetime | None = None,
) -> Analytics:
    """`days`: the last N days, today included, in the time zone `tz` (IANA name, e.g.
    Europe/Rome; unknown or missing: UTC); None: since the first analysis."""
    zone = time_zone(tz)
    now = now or datetime.now(UTC)
    today = now.astimezone(zone).date()
    with factory() as db:
        first = db.scalar(
            select(AnalysisRun.started_at)
            .where(AnalysisRun.user_id == user_id, AnalysisRun.status.in_(STATUSES))
            .order_by(AnalysisRun.started_at)
            .limit(1)
        )
        first_day = _local(first, zone).date() if first else None
        if days is None:
            start = first_day
        else:
            start = today - timedelta(days=days - 1)
        query = (
            select(AnalysisRun, ReportRow.cost_usd)
            .outerjoin(ReportRow, AnalysisRun.report_id == ReportRow.id)
            .where(AnalysisRun.user_id == user_id, AnalysisRun.status.in_(STATUSES))
        )
        if start is not None:
            # A day of margin on each side for the time zone; the exact cut is below.
            since = datetime.combine(start, datetime.min.time()) - timedelta(days=1)
            query = query.where(AnalysisRun.started_at >= since)
        rows = [
            (run, report_cost)
            for run, report_cost in db.execute(query)
            if start is None or start <= _local(run.started_at, zone).date() <= today
        ]

    result = Analytics(days=days, start=start, end=today, first_run_at=_utc(first))
    if start is not None:
        result.per_day = [Day(start + timedelta(days=i)) for i in range((today - start).days + 1)]
    by_day = {d.date: d for d in result.per_day}
    videos: dict[tuple[str, str], int] = {}
    durations: list[int] = []
    failures: Counter[str] = Counter()
    languages: Counter[str] = Counter()
    for run, report_cost in rows:
        day = by_day.get(_local(run.started_at, zone).date())
        if day is not None:
            setattr(day, run.status, getattr(day, run.status) + 1)
        result.cost_usd += run.cost_usd or 0
        result.input_tokens += run.input_tokens or 0
        result.output_tokens += run.output_tokens or 0
        if run.status == "error":
            result.failed += 1
            failures[run.error_code or "internal_error"] += 1
            continue
        if run.status == "done":
            result.new += 1
            if run.duration_ms is not None:
                durations.append(run.duration_ms)
        else:
            result.cached += 1
            result.saved_usd += report_cost or 0
        languages[run.language] += 1
        if run.youtube_id:
            videos[(run.youtube_id, run.language)] = run.video_duration_seconds or 0

    result.videos = len(videos)
    result.video_seconds = sum(videos.values())
    if durations:
        result.avg_seconds = round(sum(durations) / len(durations) / 1000, 1)
    if result.new:
        new_cost = sum((r.cost_usd or 0 for r, _ in rows if r.status == "done"), Decimal(0))
        result.avg_cost_usd = new_cost / result.new
    result.failures = failures.most_common()
    result.languages = languages.most_common()
    return result


def _utc(value: datetime | None) -> datetime | None:
    """The database keeps naive UTC times."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _local(value: datetime, zone: ZoneInfo) -> datetime:
    return _utc(value).astimezone(zone)
