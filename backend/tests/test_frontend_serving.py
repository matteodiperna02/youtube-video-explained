"""The built frontend served by the API server (FRONTEND_DIST, TODO item 2)."""

# ruff: noqa: F811 (pytest fixtures imported from test_api are used as parameters)

import pytest

from app.services.backend import sql_backend
from app.web.main import create_app
from tests.test_api import make_client, make_settings  # noqa: F401 (fixture)


@pytest.fixture
def dist(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<!doctype html><div id="root"></div>')
    (dist / "assets" / "index-abc123.js").write_text("console.log(1)")
    (dist / "favicon.svg").write_text("<svg/>")
    return dist


def test_client_routes_get_the_app_and_assets_are_cached(make_client, dist):
    client = make_client(frontend_dist=dist)
    for path in ("/", "/reports/7", "/history?q=cats", "/settings"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert '<div id="root">' in r.text
        assert r.headers["cache-control"] == "no-cache"
    asset = client.get("/assets/index-abc123.js")
    assert asset.status_code == 200 and "immutable" in asset.headers["cache-control"]
    assert client.get("/favicon.svg").text == "<svg/>"


def test_the_api_wins_over_the_frontend(make_client, dist):
    client = make_client(frontend_dist=dist)
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/docs").status_code == 200
    assert "paths" in client.get("/openapi.json").json()
    r = client.get("/api/nothing-here")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_no_files_outside_the_build(make_client, dist, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    client = make_client(frontend_dist=dist)
    r = client.get("/..%2Fsecret.txt")
    assert "secret" not in r.text


def test_a_missing_build_is_a_clear_error(db, tmp_path):
    settings = make_settings(tmp_path, frontend_dist=tmp_path / "nope")
    with pytest.raises(RuntimeError, match="npm run build"):
        create_app(settings, sql_backend(db))
