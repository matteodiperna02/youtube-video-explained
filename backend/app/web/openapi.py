"""Print the OpenAPI schema of the API, without a server or a database.

    cd backend && uv run python -m app.web.openapi > ../frontend/openapi.json

The frontend generates its TypeScript types from this file (`npm run gen:api`);
tests/test_openapi.py checks that the committed copy is up to date.
"""

import json
import tempfile
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.services.backend import sql_backend


def openapi_schema() -> dict:
    from app.web.main import create_app

    # Never connected: building the schema only reads the routes and the models.
    factory = sessionmaker(create_engine("sqlite://"))
    settings = Settings(
        llm_model="unused",
        llm_reasoning_effort=None,
        youtube_api_key=None,
        max_video_seconds=0,
        data_dir=Path(tempfile.gettempdir()),
    )
    return create_app(settings, sql_backend(factory, llm_log=False)).openapi()


def schema_json() -> str:
    return json.dumps(openapi_schema(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    print(schema_json(), end="")
