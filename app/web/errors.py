"""API errors: every error response has the same body, `{"error": {"code", "message"}}`.

Request validation errors (wrong JSON, missing fields) keep FastAPI's standard 422
body, documented in the OpenAPI schema.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.core.errors import AnalysisError
from app.services.accounts import AccountError

logger = logging.getLogger(__name__)

# HTTP status of the domain errors the API can raise before a job starts.
ANALYSIS_STATUS = {"invalid_url": 422, "unsupported_url": 422, "daily_limit": 429}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message

    @classmethod
    def from_analysis(cls, error: AnalysisError, language: str) -> "ApiError":
        return cls(ANALYSIS_STATUS.get(error.code, 400), error.code, error.message(language))


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        headers = {"Retry-After": "3600"} if exc.status == 429 else None
        return JSONResponse(error_body(exc.code, exc.message), exc.status, headers=headers)

    @app.exception_handler(AccountError)
    async def account_error(request: Request, exc: AccountError):
        # Registration problems (invalid email, short password, email taken): shown as they are.
        return JSONResponse(error_body("invalid_account", str(exc)), 400)

    @app.exception_handler(OperationalError)
    async def database_down(request: Request, exc: OperationalError):
        logger.error("Database error: %s", exc)
        return JSONResponse(
            error_body("database_unavailable", "The database is not reachable, try again later."),
            503,
        )
