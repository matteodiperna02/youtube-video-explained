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
        )
