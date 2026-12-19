"""FastAPI application: the JSON API, over the same services as the CLI. The web pages
are a separate application (frontend/, React) that talks to it only through /api.

    cd backend && uv run uvicorn app.web.main:create_app --factory --reload
    # API docs: http://127.0.0.1:8000/docs   frontend (Vite): http://127.0.0.1:5173/

Needs MySQL (DATABASE_URL): accounts, history and jobs live there. Run it as a
single process: background jobs and their locks are in-process (app/services/jobs.py).
"""

import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool

from app import APP_VERSION
from app.config import Settings
from app.db.models import utcnow
from app.services.accounts import AccountService
from app.services.avatars import AvatarStore
from app.services.backend import Backend, open_backend
from app.services.jobs import JobService
from app.services.llm_log import purge_payloads
from app.web.deps import CSRF_COOKIE, WebContext, new_csrf_token, set_csrf_cookie
from app.web.errors import install_error_handlers
from app.web.frontend import mount_api_home, mount_frontend
from app.web.routes import account, analyses, analytics, auth, history, projects, system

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
    {"name": "account", "description": "Your password and profile picture."},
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
        avatars=AvatarStore(settings.data_dir),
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
        response = await call_next(request)
        if token is None:
            set_csrf_cookie(response, request.state.csrf_token, settings)
        return response

    for module in (auth, account, analyses, analytics, history, projects, system):
        app.include_router(module.router)
    # Last: the frontend's catch-all route must not hide the API.
    if settings.frontend_dist is not None:
        mount_frontend(app, settings.frontend_dist)
    else:
        mount_api_home(app)
    return app
