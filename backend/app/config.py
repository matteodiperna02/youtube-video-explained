"""Application settings, read once from environment variables (.env)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# backend/ (the Python project) and the repository root above it, where the one .env
# shared with docker compose lives.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent

load_dotenv(REPO_ROOT / ".env")


def _path(value: str) -> Path:
    """Relative paths start from backend/, not from the current folder."""
    path = Path(value)
    return path if path.is_absolute() else BACKEND_ROOT / path


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    llm_model: str
    llm_reasoning_effort: str | None
    youtube_api_key: str | None
    max_video_seconds: int
    data_dir: Path
    chunk_max_tokens: int = 6000
    chunk_overlap_seconds: int = 30
    map_concurrency: int = 4  # parallel LLM calls in the Map step (1 = sequential BatchNode)
    # Phase 5: MySQL. Without it the app uses the file stores and has no accounts.
    database_url: str | None = None
    session_days: int = 30
    # Phase 6: web API.
    daily_analysis_limit: int = 20  # new analyses per user in 24 hours (RNF-7); cache is free
    max_concurrent_jobs: int = 2  # analyses running at the same time in the web server
    cookie_secure: bool = False  # True in production (HTTPS): cookies only over HTTPS
    # TODO item 1: log of every analysis and every LLM call (app/services/llm_log.py).
    llm_log: bool = True
    llm_log_payloads: bool = True  # also keep system prompt, user prompt and response
    llm_log_payload_days: int = 30  # prompts and responses older than this are deleted
    # One Markdown file per analysis, in the backend's logs/ folder (None: no files).
    logs_dir: Path | None = None
    # TODO item 2: built frontend (frontend/dist) served by the API server on the same
    # port; None in development, where Vite serves the frontend and proxies /api.
    frontend_dist: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = _path(os.getenv("DATA_DIR", "data"))
        return cls(
            llm_model=os.getenv("LLM_MODEL", "gpt-5.4-mini"),
            llm_reasoning_effort=os.getenv("LLM_REASONING_EFFORT") or None,
            youtube_api_key=os.getenv("YOUTUBE_API_KEY") or None,
            max_video_seconds=int(os.getenv("MAX_VIDEO_SECONDS", "10800")),
            data_dir=data_dir,
            chunk_max_tokens=int(os.getenv("CHUNK_MAX_TOKENS", "6000")),
            chunk_overlap_seconds=int(os.getenv("CHUNK_OVERLAP_SECONDS", "30")),
            map_concurrency=int(os.getenv("MAP_CONCURRENCY", "4")),
            database_url=os.getenv("DATABASE_URL") or None,
            session_days=int(os.getenv("SESSION_DAYS", "30")),
            daily_analysis_limit=int(os.getenv("DAILY_ANALYSIS_LIMIT", "20")),
            max_concurrent_jobs=int(os.getenv("MAX_CONCURRENT_JOBS", "2")),
            cookie_secure=_flag("COOKIE_SECURE", "false"),
            llm_log=_flag("LLM_LOG", "true"),
            llm_log_payloads=_flag("LLM_LOG_PAYLOADS", "true"),
            llm_log_payload_days=int(os.getenv("LLM_LOG_PAYLOAD_DAYS", "30")),
            logs_dir=_path(os.getenv("LOGS_DIR", "app/logs")),
            frontend_dist=_path(dist) if (dist := os.getenv("FRONTEND_DIST")) else None,
        )
