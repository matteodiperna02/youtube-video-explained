"""Web pages (Phase 7): HTML rendered on the server, over the same services as the API.

Every page works without JavaScript: forms are plain POSTs answered with a redirect
(post/redirect/get). HTMX only improves two things: the job status is polled
without reloading the page, and the history search updates while typing.

CSRF: the same double-submit cookie as the API (app/web/deps.py); forms send the
token in a hidden `csrf_token` field, HTMX requests in the `X-CSRF-Token` header.
"""

import secrets
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.core.errors import AnalysisError
from app.core.schemas import Report
from app.services.accounts import AccountError, LoggedUser
from app.utils.render import LABELS, render_report
from app.web.deps import (
    CSRF_COOKIE,
    CSRF_HEADER,
    Ctx,
    SessionToken,
    clear_session_cookie,
    set_session_cookie,
)
from app.web.templating import error_page, render

router = APIRouter(include_in_schema=False)

FormText = Annotated[str, Form()]
LANGUAGE_NAMES = {"it": "Italiano", "en": "English"}
OTHER_LANGUAGE_LABEL = {"it": "Riassunto in italiano", "en": "Summary in English"}


# --- Dependencies and helpers ------------------------------------------------------


def load_user(request: Request, token: SessionToken, ctx: Ctx) -> LoggedUser | None:
    """The logged-in user, or None. Kept in request.state for the navigation bar."""
    user = ctx.accounts.current_user(token)
    request.state.user = user
    return user


PageUser = Annotated[LoggedUser | None, Depends(load_user)]


def check_csrf(request: Request, csrf_token: FormText = "") -> None:
    sent = csrf_token or request.headers.get(CSRF_HEADER, "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    if not (sent and cookie and secrets.compare_digest(sent, cookie)):
        raise HTTPException(403, "The form has expired. Go back, reload the page and try again.")


Csrf = Depends(check_csrf)


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)  # 303: the browser follows with a GET


def to_login(request: Request) -> RedirectResponse:
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return redirect(f"/login?next={quote(target)}")


def safe_next(value: str) -> str:
    """Only paths of this site: `next=https://evil.example` must not redirect away."""
    if value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return value
    return "/"


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def not_found(request: Request, what: str) -> Response:
    return error_page(request, 404, "Not found", f"{what} is not in your account.")


# --- Home and analysis --------------------------------------------------------------


def home_page(
    request: Request,
    user: LoggedUser,
    ctx,
    *,
    url: str = "",
    language: str = "it",
    error: str | None = None,
    status: int = 200,
    welcome: bool = False,
) -> Response:
    return render(
        request,
        "home.html",
        {
            "recent": ctx.backend.history.list(user.id, limit=4),
            "remaining": ctx.jobs.remaining_today(user.id),
            "limit": ctx.settings.daily_analysis_limit,
            "max_hours": ctx.settings.max_video_seconds // 3600,
            "url": url,
            "language": language,
            "languages": LANGUAGE_NAMES,
            "error": error,
            "welcome": welcome,
        },
        status,
    )


@router.get("/")
def home(request: Request, user: PageUser, ctx: Ctx, welcome: bool = False):
    if user is None:
        return render(request, "landing.html", {"limit": ctx.settings.daily_analysis_limit})
    return home_page(request, user, ctx, welcome=welcome)


@router.post("/analyze", dependencies=[Csrf])
def analyze(
    request: Request,
    background: BackgroundTasks,
    user: PageUser,
    ctx: Ctx,
    url: FormText = "",
    language: FormText = "it",
):
    if user is None:
        return to_login(request)
    language = language if language in LANGUAGE_NAMES else "it"
    if not url.strip():
        message = "Paste the link of a YouTube video."
        return home_page(request, user, ctx, language=language, error=message, status=422)
    try:
        sub = ctx.jobs.submit(user.id, url, language)
    except AnalysisError as e:
        status = 429 if e.code == "daily_limit" else 422
        message = e.message(language)
        return home_page(
            request, user, ctx, url=url, language=language, error=message, status=status
        )
    if sub.job is None:  # already analyzed by someone: no wait, no cost
        return redirect(f"/reports/{sub.report_id}")
    if sub.created:
        background.add_task(ctx.jobs.run, sub.job.id)
    return redirect(f"/jobs/{sub.job.id}")


# --- Job progress -------------------------------------------------------------------


def _job_context(ctx, job) -> dict:
    message = ctx.jobs.error_message(job.error_code, job.language) if job.error_code else None
    return {
        "job": job,
        "error_message": message,
        "language_name": LANGUAGE_NAMES.get(job.language, job.language),
    }


@router.get("/jobs/{job_id}")
def job_page(request: Request, job_id: str, user: PageUser, ctx: Ctx):
    if user is None:
        return to_login(request)
    found = ctx.jobs.get(job_id[:36], user.id)
    if found is None:
        return not_found(request, "This analysis")
    job, _ = found
    if job.status == "done" and job.report_id is not None:
        return redirect(f"/reports/{job.report_id}")
    return render(request, "job.html", _job_context(ctx, job))


@router.get("/jobs/{job_id}/status")
def job_status(request: Request, job_id: str, user: PageUser, ctx: Ctx, seen: str = ""):
    """Polled by HTMX every 2 seconds. 204 while nothing changed: HTMX keeps the page as
    it is, so screen readers do not hear the same status again at every poll."""
    if user is None:
        return to_login(request)
    found = ctx.jobs.get(job_id[:36], user.id)
    if found is None:
        return not_found(request, "This analysis")
    job, _ = found
    if job.status == "done" and job.report_id is not None:
        target = f"/reports/{job.report_id}"
        return Response(headers={"HX-Redirect": target}) if is_htmx(request) else redirect(target)
    if job.status == seen and is_htmx(request):
        return Response(status_code=204)
    return render(request, "_job_status.html", _job_context(ctx, job))


# --- Report -------------------------------------------------------------------------


@router.get("/reports/{report_id}")
def report_page(request: Request, report_id: int, user: PageUser, ctx: Ctx):
    if user is None:
        return to_login(request)
    data = ctx.backend.history.get_report(user.id, report_id)
    if data is None:
        return not_found(request, "This report")
    report = Report.model_validate(data)
    language = report.summary.language
    other = "en" if language == "it" else "it"
    return render(
        request,
        "report.html",
        {
            "r": report,
            "t": LABELS[language],
            "report_id": report_id,
            "markdown": render_report(report, "md"),
            "other_language": other,
            "other_language_label": OTHER_LANGUAGE_LABEL[other],
            "language_name": LANGUAGE_NAMES[language],
        },
    )


@router.get("/reports/{report_id}/download")
def download_report(
    request: Request,
    report_id: int,
    user: PageUser,
    ctx: Ctx,
    format: Literal["md", "json"] = "md",
):
    if user is None:
        return to_login(request)
    data = ctx.backend.history.get_report(user.id, report_id)
    if data is None:
        return not_found(request, "This report")
    report = Report.model_validate(data)
    filename = f"{report.video.id}_{report.summary.language}.{format}"
    media = "text/markdown" if format == "md" else "application/json"
    return Response(
        render_report(report, format),
        media_type=f"{media}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/reports/{report_id}/forget", dependencies=[Csrf])
def forget_report(request: Request, report_id: int, user: PageUser, ctx: Ctx):
    if user is None:
        return to_login(request)
    if not ctx.backend.history.remove(user.id, report_id):
        return not_found(request, "This report")
    return redirect("/history?removed=1")


# --- History ------------------------------------------------------------------------


@router.get("/history")
def history_page(request: Request, user: PageUser, ctx: Ctx, q: str = "", removed: bool = False):
    if user is None:
        return to_login(request)
    q = q.strip()[:200]
    entries = ctx.backend.history.list(user.id, search=q or None, limit=100)
    context = {"entries": entries, "q": q, "removed": removed}
    if is_htmx(request) and request.headers.get("HX-Target") == "results":
        return render(request, "_history_results.html", context)  # live search: list only
    return render(request, "history.html", context)


# --- Accounts -----------------------------------------------------------------------


@router.get("/login")
def login_page(request: Request, user: PageUser, next: str = "/"):
    if user is not None:
        return redirect(safe_next(next))
    return render(request, "login.html", {"next": safe_next(next), "email": ""})


@router.post("/login", dependencies=[Csrf])
def login(
    request: Request,
    old_token: SessionToken,
    ctx: Ctx,
    email: FormText = "",
    password: FormText = "",
    next: FormText = "/",
):
    target = safe_next(next)
    try:
        login = ctx.accounts.login(email, password[:1024])
    except AccountError as e:
        context = {"next": target, "email": email, "error": str(e)}
        return render(request, "login.html", context, 401)
    if old_token:
        ctx.accounts.logout(old_token)
    response = redirect(target)
    set_session_cookie(response, login.token, ctx.settings)
    return response


@router.get("/register")
def register_page(request: Request, user: PageUser):
    if user is not None:
        return redirect("/")
    return render(request, "register.html", {"email": ""})


@router.post("/register", dependencies=[Csrf])
def register(
    request: Request,
    ctx: Ctx,
    email: FormText = "",
    password: FormText = "",
    password_confirm: FormText = "",
):
    def form_error(message: str, field: str):
        context = {"email": email, "error": message, "error_field": field}
        return render(request, "register.html", context, 400)

    if password != password_confirm:
        return form_error("The two passwords do not match.", "password_confirm")
    try:
        ctx.accounts.register(email, password[:1024])
    except AccountError as e:
        return form_error(str(e), "password" if "password" in str(e) else "email")
    login = ctx.accounts.login(email, password)
    response = redirect("/?welcome=1")
    set_session_cookie(response, login.token, ctx.settings)
    return response


@router.post("/logout", dependencies=[Csrf])
def logout(token: SessionToken, ctx: Ctx):
    if token:
        ctx.accounts.logout(token)
    response = redirect("/")
    clear_session_cookie(response, ctx.settings)
    return response
