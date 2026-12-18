"""The built frontend (frontend/dist), served by the API server on the same port.

Only when `FRONTEND_DIST` is set (production-like runs: `scripts/start.sh --prod`). In
development Vite serves the frontend on :5173 and proxies /api here. Same origin either
way, so the session and CSRF cookies need no CORS.

- `/assets/...`: files whose names change with their content, cached for a year.
- any other GET outside the API: a file of the build if it exists (favicon), otherwise
  `index.html`, so the client-side routes (/reports/7, /history...) open directly.
- unknown `/api/...` paths stay JSON 404s.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.web.errors import error_body

API_PREFIXES = ("api/", "docs", "redoc", "openapi.json")


class ImmutableStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def mount_frontend(app: FastAPI, dist: Path) -> None:
    dist = dist.resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise RuntimeError(f"FRONTEND_DIST={dist} has no index.html: run `npm run build`.")
    if (dist / "assets").is_dir():
        app.mount("/assets", ImmutableStaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str, request: Request):
        if path.startswith(API_PREFIXES):
            return JSONResponse(error_body("not_found", "Not found."), 404)
        file = (dist / path).resolve()
        if path and file.is_file() and file.is_relative_to(dist):
            return FileResponse(file)
        # index.html must not be cached: it names the current asset files.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def mount_api_home(app: FastAPI) -> None:
    """Without a built frontend, `/` says where things are."""

    @app.get("/", include_in_schema=False)
    def home():
        return {
            "name": app.title,
            "version": app.version,
            "docs": "/docs",
            "frontend": "run the frontend: cd frontend && npm run dev (http://127.0.0.1:5173)",
        }
