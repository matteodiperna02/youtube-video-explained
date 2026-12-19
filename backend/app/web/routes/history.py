"""History: the user's analyzed videos, a saved report, removal."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from app.core.schemas import Report
from app.utils.render import render_report
from app.web.deps import Ctx, CurrentUser, verify_csrf
from app.web.errors import ApiError
from app.web.schemas import (
    TITLE_MAX,
    ErrorOut,
    HistoryItemOut,
    HistoryOut,
    HistoryPatchIn,
)

assert TITLE_MAX == 200  # the messages below say it

router = APIRouter(
    prefix="/api/history",
    tags=["history"],
    dependencies=[Depends(verify_csrf)],
    responses={401: {"model": ErrorOut, "description": "Not logged in"}},
)

NOT_FOUND = {404: {"model": ErrorOut, "description": "No such report in your history"}}
ReportId = Annotated[
    int, Path(ge=1, description="`report_id` from the history or from an analysis")
]


def _not_found(report_id: int) -> ApiError:
    return ApiError(404, "report_not_found", "This report is not in your history.")


@router.get("", summary="Your analyzed videos")
def list_history(
    user: CurrentUser,
    ctx: Ctx,
    search: Annotated[str | None, Query(max_length=200, description="Filter by name")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    project_id: Annotated[int | None, Query(ge=1, description="Only this project")] = None,
) -> HistoryOut:
    """Most recent request first. Reopening a report costs nothing. `search` matches the
    name shown (the one you gave, or the video title)."""
    entries = ctx.backend.history.list(user.id, search=search, limit=limit, project_id=project_id)
    return HistoryOut(items=[HistoryItemOut.from_entry(e) for e in entries])


@router.get("/{report_id}/entry", summary="Your entry of a report", responses=NOT_FOUND)
def get_entry(report_id: ReportId, user: CurrentUser, ctx: Ctx) -> HistoryItemOut:
    """The name you gave the video and its project, as in the history list."""
    entry = ctx.backend.history.get(user.id, report_id)
    if entry is None:
        raise _not_found(report_id)
    return HistoryItemOut.from_entry(entry)


@router.patch(
    "/{report_id}",
    summary="Rename a video or move it to a project",
    responses={
        403: {"model": ErrorOut, "description": "Missing or wrong CSRF token"},
        422: {"model": ErrorOut, "description": "Name too long (`invalid_title`)"},
    }
    | NOT_FOUND,
)
def update_entry(
    report_id: ReportId, body: HistoryPatchIn, user: CurrentUser, ctx: Ctx
) -> HistoryItemOut:
    """Only the fields sent change. The name and the project are yours: the shared
    report, and its exports, keep the title of the video."""
    changes = {}
    if "title" in body.model_fields_set:
        if body.title and len(body.title.strip()) > TITLE_MAX:
            raise ApiError(
                422, "invalid_title", "The name can have at most 200 characters.", "title"
            )
        changes["title"] = body.title
    if "project_id" in body.model_fields_set:
        changes["project_id"] = body.project_id
    entry = ctx.backend.history.update(user.id, report_id, **changes)
    if entry is None:  # not in the history, or a project that is not yours
        if "project_id" in changes and ctx.backend.history.get(user.id, report_id):
            raise ApiError(404, "project_not_found", "No project with this id among yours.")
        raise _not_found(report_id)
    return HistoryItemOut.from_entry(entry)


@router.get(
    "/{report_id}",
    summary="A saved report",
    response_class=JSONResponse,
    responses={
        200: {
            "model": Report,
            "description": "The report: JSON (canonical), Markdown, standalone HTML page or PDF",
            "content": {
                "application/json": {},
                "text/markdown": {},
                "text/html": {},
                "application/pdf": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    }
    | NOT_FOUND,
)
def get_report(
    report_id: ReportId,
    user: CurrentUser,
    ctx: Ctx,
    format: Literal["json", "md", "html", "pdf"] = "json",
    download: Annotated[
        bool, Query(description="Send it as a file to save (`Content-Disposition`).")
    ] = False,
):
    """Only reports in your history. No YouTube or LLM calls.

    `pdf` has the look of the report page (A4, clickable timestamps, bookmarks)."""
    report = ctx.backend.history.get_report(user.id, report_id)
    if report is None:
        raise _not_found(report_id)
    if format == "json":
        response = JSONResponse(report)
    elif format == "html":
        response = HTMLResponse(render_report(report, format))
    elif format == "pdf":
        response = Response(render_report(report, format), media_type="application/pdf")
    else:
        response = PlainTextResponse(
            render_report(report, format), media_type="text/markdown; charset=utf-8"
        )
    if download:
        filename = f"{report['video']['id']}_{report['summary']['language']}.{format}"
        response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a report from your history",
    responses={403: {"model": ErrorOut, "description": "Missing or wrong CSRF token"}} | NOT_FOUND,
)
def forget(
    report_id: ReportId,
    user: CurrentUser,
    ctx: Ctx,
) -> Response:
    """Removes the entry only: the report stays in the cache for the other users (RF-13)."""
    if not ctx.backend.history.remove(user.id, report_id):
        raise _not_found(report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
