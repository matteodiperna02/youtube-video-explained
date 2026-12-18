"""The frontend's copy of the OpenAPI schema (its TypeScript types come from it) must
match the API. After changing a route or a model: `cd frontend && npm run gen:api`."""

from app.config import REPO_ROOT
from app.web.openapi import schema_json


def test_frontend_openapi_copy_is_up_to_date():
    copy = REPO_ROOT / "frontend" / "openapi.json"
    assert copy.read_text(encoding="utf-8") == schema_json(), (
        "frontend/openapi.json is out of date: run `npm run gen:api` in frontend/"
    )
