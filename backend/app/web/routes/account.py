"""The logged-in user's account: password and profile picture."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Response, UploadFile, status
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.services.avatars import MAX_BYTES
from app.web.deps import Ctx, CurrentUser, SessionToken, verify_csrf
from app.web.errors import ApiError
from app.web.schemas import ErrorOut, PasswordChange, UserOut

router = APIRouter(
    prefix="/api/account",
    tags=["account"],
    dependencies=[Depends(verify_csrf)],
    responses={401: {"model": ErrorOut, "description": "Not logged in"}},
)

CSRF_ERROR = {403: {"model": ErrorOut, "description": "Missing or wrong CSRF token"}}


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change your password",
    responses={
        400: {
            "model": ErrorOut,
            "description": "`wrong_password` (field `current_password`), `password_too_short`, "
            "`password_too_long` or `same_password` (field `new_password`)",
        }
    }
    | CSRF_ERROR,
)
def change_password(body: PasswordChange, user: CurrentUser, ctx: Ctx, token: SessionToken):
    """Needs the current password. You stay logged in here; your other sessions end."""
    ctx.accounts.change_password(
        user.id, body.current_password, body.new_password, keep_token=token
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/avatar",
    summary="Upload your profile picture",
    responses={
        400: {
            "model": ErrorOut,
            "description": "`invalid_avatar`: not a picture, unsupported type, over 5 MB",
        }
    }
    | CSRF_ERROR,
)
async def upload_avatar(
    user: CurrentUser,
    ctx: Ctx,
    avatar: Annotated[UploadFile, File(description="PNG, JPEG, WebP or GIF, up to 5 MB.")],
) -> UserOut:
    """Cropped to a 256×256 square and saved as WebP, without its metadata (EXIF, GPS).
    Replaces the previous picture."""
    data = await avatar.read(MAX_BYTES + 1)
    name = await run_in_threadpool(ctx.avatars.save, data)  # Pillow work off the event loop
    old = await run_in_threadpool(ctx.accounts.set_avatar, user.id, name)
    ctx.avatars.delete(old)
    user.avatar_file = name
    return UserOut.from_user(user)


@router.delete("/avatar", summary="Remove your profile picture", responses=CSRF_ERROR)
def remove_avatar(user: CurrentUser, ctx: Ctx) -> UserOut:
    ctx.avatars.delete(ctx.accounts.set_avatar(user.id, None))
    user.avatar_file = None
    return UserOut.from_user(user)


@router.get(
    "/avatar/{name}",
    summary="Your profile picture",
    response_class=FileResponse,
    responses={
        200: {"content": {"image/webp": {}}, "description": "WebP, 256×256"},
        404: {"model": ErrorOut, "description": "Not your current picture"},
    },
)
def avatar_file(name: Annotated[str, Path(max_length=64)], user: CurrentUser, ctx: Ctx):
    """Only the owner gets the picture: it is never shown to other users. The name
    changes with every upload, so the browser can keep the file for good."""
    path = ctx.avatars.path(name)
    if user.avatar_file != name or path is None:
        raise ApiError(404, "avatar_not_found", "This picture does not exist.")
    headers = {"Cache-Control": "private, max-age=31536000, immutable"}
    return FileResponse(path, media_type="image/webp", headers=headers)
