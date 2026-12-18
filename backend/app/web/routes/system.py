"""Health check, for Docker and the hosting (Phase 9); public limits of the service."""

from fastapi import APIRouter
from sqlalchemy import text

from app.web.deps import Ctx
from app.web.schemas import ErrorOut, HealthOut, LimitsOut

router = APIRouter(prefix="/api", tags=["system"])


@router.get(
    "/health",
    summary="Health check",
    responses={503: {"model": ErrorOut, "description": "Database not reachable"}},
)
def health(ctx: Ctx) -> HealthOut:
    with ctx.backend.factory() as db:  # OperationalError → 503 (app/web/errors.py)
        db.execute(text("SELECT 1"))
    return HealthOut(status="ok", database="ok")


@router.get("/limits", summary="Limits of the service")
def limits(ctx: Ctx) -> LimitsOut:
    """Public: shown to visitors before they sign up."""
    return LimitsOut(
        daily_limit=ctx.settings.daily_analysis_limit,
        max_video_seconds=ctx.settings.max_video_seconds,
    )
