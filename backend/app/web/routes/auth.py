"""Accounts: register, login, logout, current user, CSRF token."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.services.accounts import AccountError
from app.web.deps import (
    Ctx,
    CurrentUser,
    SessionToken,
    clear_session_cookie,
    set_session_cookie,
    verify_csrf,
)
from app.web.errors import ApiError
from app.web.schemas import Credentials, CsrfOut, ErrorOut, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"], dependencies=[Depends(verify_csrf)])

CSRF_ERROR = {403: {"model": ErrorOut, "description": "Missing or wrong CSRF token"}}


@router.get("/csrf", summary="Get the CSRF token")
def csrf(request: Request) -> CsrfOut:
    """Value of the `csrftoken` cookie, to send in the `X-CSRF-Token` header of every
    POST and DELETE. In /docs: copy it into **Authorize → X-CSRF-Token**."""
    return CsrfOut(csrf_token=request.state.csrf_token)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Create an account and log in",
    responses={
        400: {
            "model": ErrorOut,
            "description": "`invalid_email`, `password_too_short`, `password_too_long` or "
            "`email_taken`, with `field`",
        }
    }
    | CSRF_ERROR,
)
def register(body: Credentials, response: Response, ctx: Ctx) -> UserOut:
    """Password of 8-128 characters, stored as an Argon2id hash. The new user is
    logged in at once (session cookie)."""
    ctx.accounts.register(body.email, body.password)
    login = ctx.accounts.login(body.email, body.password)
    set_session_cookie(response, login.token, ctx.settings)
    return UserOut.from_user(login.user)


@router.post(
    "/login",
    summary="Log in",
    responses={401: {"model": ErrorOut, "description": "Wrong email or password"}} | CSRF_ERROR,
)
def login(
    body: Credentials,
    response: Response,
    old_token: SessionToken,
    ctx: Ctx,
) -> UserOut:
    """Sets the `session` cookie (HttpOnly, SameSite=Lax), valid for `SESSION_DAYS` days.
    The same message for unknown email and wrong password."""
    try:
        login = ctx.accounts.login(body.email, body.password)
    except AccountError as e:
        raise ApiError(401, "invalid_credentials", str(e)) from None
    if old_token:
        ctx.accounts.logout(old_token)  # one browser, one session
    set_session_cookie(response, login.token, ctx.settings)
    return UserOut.from_user(login.user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out",
    responses=CSRF_ERROR,
)
def logout(
    response: Response,
    token: SessionToken,
    ctx: Ctx,
) -> None:
    """Deletes the session from the database, not only the cookie."""
    if token:
        ctx.accounts.logout(token)
    clear_session_cookie(response, ctx.settings)


@router.get(
    "/me",
    summary="Current user",
    responses={401: {"model": ErrorOut, "description": "Not logged in"}},
)
def me(user: CurrentUser) -> UserOut:
    return UserOut.from_user(user)
