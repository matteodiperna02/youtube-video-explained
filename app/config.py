"""Application settings, read once from environment variables (.env)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")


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

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(os.getenv("DATA_DIR", "data"))
        if not data_dir.is_absolute():
            data_dir = PROJECT_ROOT / data_dir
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
            cookie_secure=os.getenv("COOKIE_SECURE", "false").lower() in ("1", "true", "yes"),
        )
