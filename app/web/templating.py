"""Jinja2 templates of the web pages (Phase 7) and the helpers they share."""

from datetime import UTC, datetime
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.utils.chunking import format_timestamp

WEB_DIR = Path(__file__).parent
STATIC_DIR = WEB_DIR / "static"
ASSET_VERSION = "8"  # bump when static files change, so browsers do not keep old copies

templates = Jinja2Templates(directory=WEB_DIR / "templates")
templates.env.filters["timestamp"] = format_timestamp
templates.env.globals["asset_version"] = ASSET_VERSION


def _iso_utc(value: datetime | None) -> str:
    """Naive UTC datetimes from the database → ISO 8601 with the offset, for <time>."""
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat(timespec="seconds")


def _utc_label(value: datetime | None) -> str:
    """Readable fallback for <time>; app.js replaces it with the browser's local time."""
    return value.strftime("%d %b %Y, %H:%M UTC") if value else ""


templates.env.filters["iso_utc"] = _iso_utc
templates.env.filters["utc_label"] = _utc_label


def render(request: Request, name: str, context: dict | None = None, status: int = 200):
    """Renders a page with the values every page needs: user, CSRF token, current path."""
    state = request.state
    page = {
        "user": getattr(state, "user", None),
        "csrf_token": getattr(state, "csrf_token", ""),
        "path": request.url.path,
    }
    return templates.TemplateResponse(request, name, page | (context or {}), status_code=status)


def error_page(request: Request, status: int, title: str, message: str) -> HTMLResponse:
    return render(request, "error.html", {"title": title, "message": message}, status)
