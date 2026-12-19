"""Analytics of the logged-in user (TODO item 5)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.services.analytics import user_analytics
from app.web.deps import Ctx, CurrentUser
from app.web.schemas import AnalyticsDayOut, AnalyticsOut, CountOut, ErrorOut

router = APIRouter(
    prefix="/api/analytics",
    tags=["analytics"],
    responses={401: {"model": ErrorOut, "description": "Not logged in"}},
)


@router.get("", summary="Your analytics")
def get_analytics(
    user: CurrentUser,
    ctx: Ctx,
    period: Annotated[
        Literal["7", "30", "90", "all"], Query(description="Last 7, 30 or 90 days, or all")
    ] = "30",
    tz: Annotated[
        str | None,
        Query(max_length=64, description="Your time zone (IANA, e.g. Europe/Rome); default UTC"),
    ] = None,
) -> AnalyticsOut:
    """Your new, cached and failed analyses with their real cost, from the analysis log.
    Only your own; numbers only (no prompts, responses or error details)."""
    a = user_analytics(
        ctx.backend.factory, user.id, days=None if period == "all" else int(period), tz=tz
    )
    return AnalyticsOut(
        days=a.days,
        start=a.start,
        end=a.end,
        log_enabled=ctx.settings.llm_log,
        first_run_at=a.first_run_at,
        new=a.new,
        cached=a.cached,
        failed=a.failed,
        videos=a.videos,
        video_seconds=a.video_seconds,
        cost_usd=float(a.cost_usd),
        saved_usd=float(a.saved_usd),
        input_tokens=a.input_tokens,
        output_tokens=a.output_tokens,
        avg_seconds=a.avg_seconds,
        avg_cost_usd=None if a.avg_cost_usd is None else float(a.avg_cost_usd),
        per_day=[
            AnalyticsDayOut(date=d.date, done=d.done, cached=d.cached, error=d.error)
            for d in a.per_day
        ],
        failures=[CountOut(key=k, count=n) for k, n in a.failures],
        languages=[CountOut(key=k, count=n) for k, n in a.languages],
    )
