"""Shared state and dependencies of the API: session cookie, current user, CSRF check.

Authentication: after login the browser holds a `session` cookie with a random
token (HttpOnly, SameSite=Lax); the database keeps only its SHA-256, the same
`sessions` table the CLI uses.

CSRF: a cookie alone would let another site send requests in the user's name.
Every unsafe request (POST, PUT, PATCH, DELETE) must repeat the value of the
`csrftoken` cookie in the `X-CSRF-Token` header ("double submit cookie"). Another
site cannot read the cookie, so it cannot write the header. The middleware in
main.py gives every client the cookie; `GET /api/auth/csrf` returns its value.
"""

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response, Security
from fastapi.security import APIKeyCookie, APIKeyHeader

from app.config import Settings
from app.services.accounts import AccountService, LoggedUser
from app.services.avatars import AvatarStore
from app.services.backend import Backend
from app.services.jobs import JobService
from app.web.errors import ApiError

SESSION_COOKIE = "session"
CSRF_COOKIE = "csrftoken"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# Declared as security schemes so that /docs shows them under "Authorize".
session_cookie = APIKeyCookie(
    name=SESSION_COOKIE,
    scheme_name="sessionCookie",
    auto_error=False,
    description="Set by `POST /api/auth/login`; the browser sends it by itself.",
)
csrf_header = APIKeyHeader(
    name=CSRF_HEADER,
    scheme_name="csrfToken",
    auto_error=False,
    description="Value from `GET /api/auth/csrf`. Needed by every POST and DELETE.",
)


@dataclass
class WebContext:
    settings: Settings
    backend: Backend
    accounts: AccountService
    jobs: JobService
    avatars: AvatarStore


def get_ctx(request: Request) -> WebContext:
    return request.app.state.ctx


SessionToken = Annotated[str | None, Security(session_cookie)]


def current_user(request: Request, token: SessionToken) -> LoggedUser:
    user = get_ctx(request).accounts.current_user(token)
    if user is None:
        raise ApiError(401, "not_authenticated", "You are not logged in.")
    return user


def verify_csrf(request: Request, header: Annotated[str | None, Security(csrf_header)]) -> None:
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise ApiError(
            403,
            "csrf_failed",
            f"Missing or wrong CSRF token: read it from GET /api/auth/csrf "
            f"and send it in the {CSRF_HEADER} header.",
        )


# Parameter types for the routes: `user: CurrentUser, ctx: Ctx`.
CurrentUser = Annotated[LoggedUser, Depends(current_user)]
Ctx = Annotated[WebContext, Depends(get_ctx)]


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response, token: str, settings: Settings) -> None:
    # Not HttpOnly: the frontend (frontend/src/api/client.ts) reads it to fill the header.
    response.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,
        samesite="lax",
    )


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,  # not readable by JavaScript: an XSS cannot steal the session
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
    )
