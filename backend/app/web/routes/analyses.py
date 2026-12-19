"""Analyses: start one (`POST`) and poll its status (`GET`)."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request, Response, status

from app.core.errors import AnalysisError
from app.web.deps import Ctx, CurrentUser, verify_csrf
from app.web.errors import ApiError
from app.web.messages import request_language
from app.web.schemas import AnalysisIn, AnalysisOut, ErrorDetail, ErrorOut, QuotaOut

router = APIRouter(
    prefix="/api/analyses",
    tags=["analyses"],
    dependencies=[Depends(verify_csrf)],
    responses={401: {"model": ErrorOut, "description": "Not logged in"}},
)


@router.get("/quota", summary="Your daily limit")
def quota(user: CurrentUser, ctx: Ctx) -> QuotaOut:
    """New analyses left in the last 24 hours. Reports already in the cache do not count."""
    return QuotaOut(
        daily_limit=ctx.settings.daily_analysis_limit,
        remaining_today=ctx.jobs.remaining_today(user.id),
        max_video_seconds=ctx.settings.max_video_seconds,
    )


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Analyze a video",
    responses={
        200: {"model": AnalysisOut, "description": "Report already in the cache: done at once"},
        202: {"description": "Job created (or the same job already active): poll it"},
        403: {"model": ErrorOut, "description": "Missing or wrong CSRF token"},
        422: {"description": "Invalid or unsupported link (`error`), or invalid body (`detail`)"},
        429: {"model": ErrorOut, "description": "Daily limit of new analyses reached"},
    },
)
def submit(
    request: Request,
    body: AnalysisIn,
    response: Response,
    background: BackgroundTasks,
    user: CurrentUser,
    ctx: Ctx,
) -> AnalysisOut:
    """Summarizes a YouTube video in `it` or `en`.

    - **200**: the report already exists (any user may have asked for it): it is added
      to your history and returned in `report`. No cost, does not count for the limit.
    - **202**: a background job: poll `GET /api/analyses/{job_id}` every 2 seconds
      until `status` is `done` or `error`. Sending the same request again while the job
      is active returns the same job.
    """
    try:
        sub = ctx.jobs.submit(user.id, body.url, body.language)
    except AnalysisError as e:
        language = request_language(request) or body.language
        raise ApiError.from_analysis(e, language) from None

    if sub.job is None:
        response.status_code = status.HTTP_200_OK
        return AnalysisOut(
            job_id=None,
            status="done",
            youtube_id=sub.youtube_id,
            language=sub.language,
            from_cache=True,
            report_id=sub.report_id,
            report=sub.report,
        )
    if sub.created:
        # Runs after the response is sent, in a worker thread (the flow is blocking).
        background.add_task(ctx.jobs.run, sub.job.id)
    return AnalysisOut.from_job(sub.job)


@router.get(
    "/{job_id}",
    summary="Status of an analysis",
    responses={404: {"model": ErrorOut, "description": "No such job among yours"}},
)
def get_analysis(
    request: Request,
    job_id: Annotated[
        str, Path(max_length=36, description="`job_id` returned by `POST /api/analyses`")
    ],
    user: CurrentUser,
    ctx: Ctx,
) -> AnalysisOut:
    """`queued` → `running` → `done` (with `report`) or `error` (with `error.code` and a
    message in the language of `Accept-Language`, else of the analysis).

    `progress` tells the real stage of a started job and, for long videos, how many
    chunks are summarized out of how many."""
    found = ctx.jobs.get(job_id, user.id)
    if found is None:
        raise ApiError(404, "job_not_found", "No analysis with this id among yours.")
    job, report = found
    error = None
    if job.status == "error" and job.error_code:
        language = request_language(request) or job.language
        message = ctx.jobs.error_message(job.error_code, language)
        error = ErrorDetail(code=job.error_code, message=message)
    progress = ctx.jobs.progress(job.id)
    return AnalysisOut.from_job(job, report=report, error=error, progress=progress)
