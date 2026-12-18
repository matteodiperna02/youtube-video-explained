"""Error responses.

API (`/api/...`): every error has the same body, `{"error": {"code", "message", "field"}}`
(`field`: the form field the problem belongs to, or null), with the message in the
language of `Accept-Language` (app/web/messages.py);
request validation errors (wrong JSON, missing fields) keep FastAPI's standard 422
body, documented in the OpenAPI schema. The web pages are a separate application
(frontend/), so every answer here is JSON.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.core.errors import AnalysisError
from app.services.accounts import AccountError
from app.services.avatars import AvatarError
from app.web.messages import request_language, translate

logger = logging.getLogger(__name__)

# HTTP status of the domain errors the API can raise before a job starts.
ANALYSIS_STATUS = {"invalid_url": 422, "unsupported_url": 422, "daily_limit": 429}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message  # English (translated when sent) or already translated
        self.field = field

    @classmethod
    def from_analysis(cls, error: AnalysisError, language: str) -> "ApiError":
        return cls(ANALYSIS_STATUS.get(error.code, 400), error.code, error.message(language))


def error_body(code: str, message: str, field: str | None = None) -> dict:
    return {"error": {"code": code, "message": message, "field": field}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        headers = {"Retry-After": "3600"} if exc.status == 429 else None
        message = translate(exc.message, request_language(request))
        return JSONResponse(error_body(exc.code, message, exc.field), exc.status, headers=headers)

    @app.exception_handler(AccountError)
    async def account_error(request: Request, exc: AccountError):
        # Invalid email, short password, email taken, wrong current password...
        message = translate(str(exc), request_language(request))
        return JSONResponse(error_body(exc.code, message, exc.field), 400)

    @app.exception_handler(AvatarError)
    async def avatar_error(request: Request, exc: AvatarError):
        message = translate(str(exc), request_language(request))
        return JSONResponse(error_body("invalid_avatar", message, "avatar"), 400)

    @app.exception_handler(OperationalError)
    async def database_down(request: Request, exc: OperationalError):
        logger.error("Database error: %s", exc)
        message = translate(
            "The database is not reachable, try again later.", request_language(request)
        )
        return JSONResponse(error_body("database_unavailable", message), 503)
