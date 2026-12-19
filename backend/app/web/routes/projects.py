"""Projects: folders of the user's reports (TODO item 7)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.db.repositories import ProjectNameTaken
from app.web.deps import Ctx, CurrentUser, verify_csrf
from app.web.errors import ApiError
from app.web.schemas import PROJECT_NAME_MAX, ErrorOut, ProjectIn, ProjectOut, ProjectsOut

assert PROJECT_NAME_MAX == 60  # the messages below say it

router = APIRouter(
    prefix="/api/projects",
    tags=["projects"],
    dependencies=[Depends(verify_csrf)],
    responses={401: {"model": ErrorOut, "description": "Not logged in"}},
)

ProjectId = Annotated[int, Path(ge=1)]
NOT_FOUND = {404: {"model": ErrorOut, "description": "No such project among yours"}}
WRITE = {
    403: {"model": ErrorOut, "description": "Missing or wrong CSRF token"},
    409: {"model": ErrorOut, "description": "You already have a project with this name"},
    422: {"model": ErrorOut, "description": "Empty or too long name (`invalid_project_name`)"},
}


def _name(body: ProjectIn) -> str:
    name = " ".join(body.name.split())  # no spaces at the ends, no double spaces
    if not name or len(name) > PROJECT_NAME_MAX:
        raise ApiError(
            422,
            "invalid_project_name",
            "The name of a project must have 1 to 60 characters.",
            "name",
        )
    return name


def _taken() -> ApiError:
    return ApiError(409, "project_name_taken", "You already have a project with this name.", "name")


def _not_found() -> ApiError:
    return ApiError(404, "project_not_found", "No project with this id among yours.")


@router.get("", summary="Your projects")
def list_projects(user: CurrentUser, ctx: Ctx) -> ProjectsOut:
    """By name, each with the number of its reports. Their reports: `GET /api/history?project_id=`."""
    return ProjectsOut(items=[ProjectOut.from_entry(p) for p in ctx.backend.projects.list(user.id)])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a project", responses=WRITE)
def create_project(body: ProjectIn, user: CurrentUser, ctx: Ctx) -> ProjectOut:
    """Move reports into it with `PATCH /api/history/{report_id}`."""
    try:
        return ProjectOut.from_entry(ctx.backend.projects.create(user.id, _name(body)))
    except ProjectNameTaken:
        raise _taken() from None


@router.get("/{project_id}", summary="A project", responses=NOT_FOUND)
def get_project(project_id: ProjectId, user: CurrentUser, ctx: Ctx) -> ProjectOut:
    project = ctx.backend.projects.get(user.id, project_id)
    if project is None:
        raise _not_found()
    return ProjectOut.from_entry(project)


@router.patch("/{project_id}", summary="Rename a project", responses=WRITE | NOT_FOUND)
def rename_project(
    project_id: ProjectId, body: ProjectIn, user: CurrentUser, ctx: Ctx
) -> ProjectOut:
    try:
        project = ctx.backend.projects.rename(user.id, project_id, _name(body))
    except ProjectNameTaken:
        raise _taken() from None
    if project is None:
        raise _not_found()
    return ProjectOut.from_entry(project)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a project",
    responses={403: WRITE[403]} | NOT_FOUND,
)
def delete_project(project_id: ProjectId, user: CurrentUser, ctx: Ctx) -> Response:
    """Its reports stay in your history, outside any project."""
    if not ctx.backend.projects.delete(user.id, project_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
