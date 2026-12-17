"""FastAPI application: the JSON API (Phase 6) and the web pages (Phase 7), over the
same services as the CLI.

    uv run uvicorn app.web.main:create_app --factory --reload
    # pages: http://127.0.0.1:8000/   API docs: http://127.0.0.1:8000/docs

Needs MySQL (DATABASE_URL): accounts, history and jobs live there. Run it as a
single process: background jobs and their locks are in-process (app/services/jobs.py).
"""

import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app import APP_VERSION
from app.config import Settings
from app.db.models import utcnow
from app.services.accounts import AccountService
from app.services.backend import Backend, open_backend
from app.services.jobs import JobService
from app.services.llm_log import purge_payloads
from app.web.deps import CSRF_COOKIE, WebContext, new_csrf_token, set_csrf_cookie
from app.web.errors import install_error_handlers
from app.web.i18n import ui_language, ui_theme
from app.web.routes import analyses, auth, history, pages, system
from app.web.templating import STATIC_DIR

logger = logging.getLogger(__name__)

DESCRIPTION = """
Turn a YouTube video into a structured report: overview, key points, sections with
timestamps, conclusions. Same PocketFlow flow as the CLI.

**Try it here:**
1. `GET /api/auth/csrf`, copy `csrf_token` into **Authorize → X-CSRF-Token**.
2. `POST /api/auth/register` (or `login`): the browser keeps the session cookie.
3. `POST /api/analyses` with a video link, then poll `GET /api/analyses/{job_id}`.
4. `GET /api/history`, and `GET /api/history/{report_id}?format=html` to read a report.

Errors have the body `{"error": {"code", "message"}}`; invalid request bodies keep
FastAPI's standard `422` with `detail`.
"""

TAGS = [
    {"name": "auth", "description": "Accounts and cookie sessions, CSRF token."},
    {"name": "analyses", "description": "Start an analysis and poll its status."},
    {"name": "history", "description": "Your analyzed videos and saved reports."},
    {"name": "system", "description": "Health check."},
]


def create_app(settings: Settings | None = None, backend: Backend | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if backend is None:
        if not settings.database_url:
            raise RuntimeError(
                "The web API needs MySQL: set DATABASE_URL in .env "
                "and start it with `docker compose up -d db`."
            )
        backend = open_backend(settings)
    ctx = WebContext(
        settings=settings,
        backend=backend,
        accounts=AccountService(backend.users, settings.session_days),
        jobs=JobService(settings, backend),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        failed = await run_in_threadpool(ctx.jobs.recover)
        if failed:
            logger.warning("%d jobs of a previous run marked as interrupted", failed)
        if backend.llm_log is not None:  # retention of prompts and responses (TODO item 1)
            cutoff = utcnow() - timedelta(days=settings.llm_log_payload_days)
            purged = await run_in_threadpool(purge_payloads, backend.llm_log, cutoff)
            if purged:
                logger.info(
                    "LLM log: %d prompts and responses older than %s deleted", purged, cutoff
                )
        yield

    app = FastAPI(
        title="YouTube video explained",
        version=APP_VERSION,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.state.ctx = ctx
    install_error_handlers(app)

    @app.middleware("http")
    async def csrf_cookie(request: Request, call_next):
        """Every client gets a CSRF cookie at its first request (app/web/deps.py)."""
        token = request.cookies.get(CSRF_COOKIE)
        request.state.csrf_token = token or new_csrf_token()
        request.state.lang = ui_language(request)
        request.state.theme = ui_theme(request)
        response = await call_next(request)
        if token is None:
            set_csrf_cookie(response, request.state.csrf_token, settings)
        return response

    for module in (auth, analyses, history, system, pages):
        app.include_router(module.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
