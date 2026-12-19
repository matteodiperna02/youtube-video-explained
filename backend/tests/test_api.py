"""Web API (Phase 6) end to end, with fake YouTube and LLM and the `db` database.

The first test is the Phase 6 exit criterion: the whole flow through the API.
FastAPI's TestClient runs the background job before returning the response, so a
job is already finished when the test polls it.
"""

import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete

from app.config import Settings
from app.core.errors import AnalysisError
from app.db.database import make_session_factory
from app.db.models import AnalysisJob, Base
from app.services.analysis import AnalysisResult
from app.services.backend import sql_backend
from app.services.jobs import JobService
from app.web.deps import CSRF_HEADER
from app.web.main import create_app
from tests.conftest import VIDEO_ID, make_transcript, make_video

PASSWORD = "correct horse battery"
URL = f"https://youtu.be/{VIDEO_ID}"
OTHER_ID = "aircAruvnKk"


def make_settings(tmp_path, **kw) -> Settings:
    return Settings(
        llm_model="gpt-5.4-mini",
        llm_reasoning_effort="low",
        youtube_api_key=None,
        max_video_seconds=3 * 3600,
        data_dir=tmp_path,
        **kw,
    )


@pytest.fixture
def make_client(db, tmp_path):
    """make_client(**settings) → a TestClient with its CSRF token in the headers."""
    clients = []

    def make(**kw):
        app = create_app(make_settings(tmp_path, **kw), sql_backend(db))
        client = TestClient(app)
        client.__enter__()  # runs the lifespan (job recovery)
        token = client.get("/api/auth/csrf").json()["csrf_token"]
        client.headers[CSRF_HEADER] = token
        clients.append(client)
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


def register(client, email="ada@example.com", password=PASSWORD):
    r = client.post("/api/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    return r.json()


def analyze(client, url=URL, language="it"):
    return client.post("/api/analyses", json={"url": url, "language": language})


# --- Exit criterion -------------------------------------------------------------


def test_whole_flow_through_the_api(client, fake_youtube, fake_llm):
    yt = fake_youtube()
    llm = fake_llm()
    register(client)

    r = analyze(client)
    assert r.status_code == 202
    job = r.json()
    assert job["status"] == "queued" and job["job_id"] and not job["from_cache"]

    r = client.get(f"/api/analyses/{job['job_id']}")
    assert r.status_code == 200
    done = r.json()
    assert done["status"] == "done"
    assert done["error"] is None
    assert done["report"]["video"]["id"] == VIDEO_ID
    assert done["report"]["summary"]["language"] == "it"
    assert done["created_at"].endswith("Z")  # UTC
    report_id = done["report_id"]

    items = client.get("/api/history").json()["items"]
    assert [i["report_id"] for i in items] == [report_id]
    assert items[0]["title"] == "Test video"

    assert client.get(f"/api/history/{report_id}").json() == done["report"]
    html = client.get(f"/api/history/{report_id}", params={"format": "html"})
    assert html.headers["content-type"].startswith("text/html")
    assert "Test video" in html.text
    md = client.get(f"/api/history/{report_id}", params={"format": "md"})
    assert md.headers["content-type"].startswith("text/markdown")

    # The same video again: from the cache, no job, no new YouTube or LLM call.
    r = analyze(client)
    assert r.status_code == 200
    cached = r.json()
    assert cached["from_cache"] and cached["job_id"] is None and cached["status"] == "done"
    assert cached["report_id"] == report_id
    assert (yt.transcript_calls, llm.calls) == (1, 1)


# --- Accounts and security ------------------------------------------------------


def test_csrf_token_is_required_for_unsafe_requests(client):
    for headers in ({CSRF_HEADER: ""}, {CSRF_HEADER: "wrong"}):
        r = client.post(
            "/api/auth/register",
            json={"email": "ada@example.com", "password": PASSWORD},
            headers=headers,
        )
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "csrf_failed"
    register(client)  # with the right token
    del client.headers[CSRF_HEADER]
    assert client.delete("/api/history/1").status_code == 403
    assert client.get("/api/auth/me").status_code == 200  # GET needs no token


def test_cookies_are_httponly_and_samesite(client):
    r = client.post("/api/auth/register", json={"email": "ada@example.com", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie


def test_requests_without_login_are_refused(client):
    assert analyze(client).status_code == 401
    assert client.get("/api/history").status_code == 401
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.json() == {
        "error": {"code": "not_authenticated", "message": "You are not logged in.", "field": None}
    }


def test_login_logout(client, make_client):
    register(client)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    r = client.post("/api/auth/login", json={"email": "ada@example.com", "password": "nope-nope"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"

    r = client.post("/api/auth/login", json={"email": "ADA@example.com", "password": PASSWORD})
    assert r.status_code == 200
    assert client.get("/api/auth/me").json()["email"] == "ada@example.com"


def test_logout_ends_the_session_in_the_database(client, make_client):
    register(client)
    token = client.cookies.get("session")
    client.post("/api/auth/logout")
    thief = make_client()
    thief.cookies.set("session", token)
    assert thief.get("/api/auth/me").status_code == 401


def test_register_errors(client):
    register(client)
    r = client.post("/api/auth/register", json={"email": "ada@example.com", "password": PASSWORD})
    assert r.status_code == 400
    assert r.json()["error"] == {
        "code": "email_taken",
        "message": "An account with this email already exists.",
        "field": "email",
    }
    r = client.post("/api/auth/register", json={"email": "bob@example.com", "password": "short"})
    assert r.status_code == 400
    assert (r.json()["error"]["code"], r.json()["error"]["field"]) == (
        "password_too_short",
        "password",
    )
    assert "at least 8" in r.json()["error"]["message"]
    r = client.post("/api/auth/register", json={"email": "bob@", "password": PASSWORD})
    assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("invalid_email", "email")
    r = client.post("/api/auth/register", json={"email": "bob@example.com"})
    assert r.status_code == 422  # FastAPI validation: missing field


# --- Analyses -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "language", "code", "text"),
    [
        ("https://vimeo.com/123", "en", "invalid_url", "does not look like a youtube video"),
        ("https://www.youtube.com/playlist?list=PL123", "it", "unsupported_url", "playlist"),
    ],
)
def test_bad_links_are_refused_before_any_job(client, db, fake_youtube, url, language, code, text):
    yt = fake_youtube()
    register(client)
    r = analyze(client, url, language)
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == code
    assert text in error["message"].lower()
    assert yt.transcript_calls == 0
    with db() as s:
        assert s.query(AnalysisJob).count() == 0


def test_failed_job_reports_the_error_in_its_language(client, fake_youtube, fake_llm):
    fake_youtube(transcript_error=AnalysisError("youtube_blocked"))
    llm = fake_llm()
    register(client)
    job = analyze(client, language="it").json()
    r = client.get(f"/api/analyses/{job['job_id']}").json()
    assert r["status"] == "error"
    assert r["error"]["code"] == "youtube_blocked"
    assert r["error"]["message"].startswith("YouTube non risponde")
    assert r["report"] is None and r["report_id"] is None
    assert llm.calls == 0
    assert client.get("/api/history").json()["items"] == []


def test_video_too_long_message_has_the_limit(client, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(minutes=200))
    fake_llm()
    register(client)
    job = analyze(client, language="en").json()
    error = client.get(f"/api/analyses/{job['job_id']}").json()["error"]
    assert error == {
        "code": "video_too_long",
        "message": "The video is longer than 3 hours, the current limit.",
        "field": None,
    }


def test_unexpected_error_becomes_internal_error(client, fake_youtube, fake_llm, monkeypatch):
    fake_youtube()
    fake_llm()

    def boom(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(client.app.state.ctx.jobs, "analyze", boom)
    register(client)
    job = analyze(client).json()
    r = client.get(f"/api/analyses/{job['job_id']}").json()
    assert (r["status"], r["error"]["code"]) == ("error", "internal_error")


def test_jobs_and_reports_are_private(client, make_client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    job = analyze(client).json()
    report_id = client.get(f"/api/analyses/{job['job_id']}").json()["report_id"]

    other = make_client()
    register(other, "bob@example.com")
    r = other.get(f"/api/analyses/{job['job_id']}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "job_not_found"
    assert other.get(f"/api/history/{report_id}").status_code == 404
    assert other.delete(f"/api/history/{report_id}").status_code == 404


def test_second_user_gets_the_report_from_the_cache(client, make_client, fake_youtube, fake_llm):
    yt = fake_youtube()
    llm = fake_llm()
    register(client)
    job = analyze(client).json()
    report_id = client.get(f"/api/analyses/{job['job_id']}").json()["report_id"]

    other = make_client()
    register(other, "bob@example.com")
    r = analyze(other)
    assert r.status_code == 200 and r.json()["report_id"] == report_id
    assert [i["report_id"] for i in other.get("/api/history").json()["items"]] == [report_id]
    assert (yt.transcript_calls, llm.calls) == (1, 1)


def test_daily_limit_counts_new_analyses_only(make_client, fake_youtube, fake_llm):
    client = make_client(daily_analysis_limit=1)
    yt = fake_youtube()
    fake_llm()
    register(client)
    assert analyze(client).status_code == 202

    yt.metadata = make_video(OTHER_ID)
    yt.transcript = make_transcript(video_id=OTHER_ID)
    r = analyze(client, f"https://youtu.be/{OTHER_ID}", "en")
    assert r.status_code == 429
    assert r.headers["retry-after"] == "3600"
    assert r.json()["error"]["code"] == "daily_limit"
    assert "limit of 1 new analyses" in r.json()["error"]["message"]

    assert analyze(client).status_code == 200  # cached reports are always allowed


def test_forget_keeps_the_cached_report(client, fake_youtube, fake_llm):
    fake_youtube()
    llm = fake_llm()
    register(client)
    job = analyze(client).json()
    report_id = client.get(f"/api/analyses/{job['job_id']}").json()["report_id"]

    assert client.delete(f"/api/history/{report_id}").status_code == 204
    assert client.get("/api/history").json()["items"] == []
    assert client.get(f"/api/history/{report_id}").status_code == 404
    assert client.delete(f"/api/history/{report_id}").status_code == 404

    assert analyze(client).status_code == 200  # back from the cache, no LLM call
    assert llm.calls == 1


def test_history_search_and_limit_validation(client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    analyze(client)
    assert len(client.get("/api/history", params={"search": "test"}).json()["items"]) == 1
    assert client.get("/api/history", params={"search": "nothing"}).json()["items"] == []
    assert client.get("/api/history", params={"limit": 0}).status_code == 422


# --- Job service: deduplication, locks, recovery --------------------------------


def make_jobs(db, tmp_path, analyze_fn=None, **kw) -> JobService:
    backend = sql_backend(db)
    kwargs = {"analyze_fn": analyze_fn} if analyze_fn else {}
    return JobService(make_settings(tmp_path, **kw), backend, **kwargs)


def new_user(db, email="ada@example.com") -> int:
    return sql_backend(db).users.create(email, "hash").id


@pytest.fixture(params=["sqlite-file", "mysql"])
def thread_db(request, tmp_path):
    """For tests with real threads: one connection per thread, as in production.

    The `db` fixture's in-memory SQLite has a single connection shared by all
    threads, which SQLite does not allow at the same time.
    """
    if request.param == "sqlite-file":
        engine = create_engine(
            f"sqlite:///{tmp_path / 'threads.db'}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        Base.metadata.create_all(engine)
        yield make_session_factory(engine)
        engine.dispose()
        return
    engine = request.getfixturevalue("mysql_engine")
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(delete(table))
    yield make_session_factory(engine)


def test_same_request_twice_returns_the_active_job(db, tmp_path):
    jobs = make_jobs(db, tmp_path)
    user = new_user(db)
    first = jobs.submit(user, URL, "it")
    second = jobs.submit(user, f"https://www.youtube.com/watch?v={VIDEO_ID}&t=10", "it")
    assert first.created and not second.created
    assert second.job.id == first.job.id
    assert jobs.submit(user, URL, "en").job.id != first.job.id  # other language, other job


def test_jobs_for_the_same_video_never_run_together(thread_db, tmp_path):
    db = thread_db
    running = {"now": 0, "max": 0}
    guard = threading.Lock()

    def slow_analyze(url, **kwargs):
        with guard:
            running["now"] += 1
            running["max"] = max(running["max"], running["now"])
        time.sleep(0.05)
        with guard:
            running["now"] -= 1
        raise AnalysisError("summary_failed")

    jobs = make_jobs(db, tmp_path, analyze_fn=slow_analyze, max_concurrent_jobs=4)
    ids = [jobs.submit(new_user(db, f"u{i}@example.com"), URL, "it").job.id for i in range(3)]
    threads = [threading.Thread(target=jobs.run, args=(i,)) for i in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert running["max"] == 1
    assert {jobs.jobs.get(i).status for i in ids} == {"error"}


def test_concurrent_jobs_are_capped(thread_db, tmp_path):
    db = thread_db
    running = {"now": 0, "max": 0}
    guard = threading.Lock()

    def slow_analyze(url, **kwargs):
        with guard:
            running["now"] += 1
            running["max"] = max(running["max"], running["now"])
        time.sleep(0.05)
        with guard:
            running["now"] -= 1
        return AnalysisResult(output="", report={}, report_id="1", from_cache=False)

    jobs = make_jobs(db, tmp_path, analyze_fn=slow_analyze, max_concurrent_jobs=2)
    user = new_user(db)
    videos = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc", "ddddddddddd"]
    ids = [jobs.submit(user, v, "it").job.id for v in videos]
    jobs.jobs.set_done = lambda job_id, report_id: None  # no report row 1 in this test
    threads = [threading.Thread(target=jobs.run, args=(i,)) for i in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert running["max"] == 2


def test_jobs_left_by_a_stopped_server_are_marked_interrupted(db, tmp_path, make_client):
    jobs = make_jobs(db, tmp_path)
    user = new_user(db)
    queued = jobs.submit(user, URL, "it").job.id
    running = jobs.submit(user, URL, "en").job.id
    jobs.jobs.set_running(running)

    make_client()  # app startup
    for job_id in (queued, running):
        job = jobs.jobs.get(job_id)
        assert (job.status, job.error_code) == ("error", "job_interrupted")
    jobs.run(queued)  # a finished job is never run again
    assert jobs.jobs.get(queued).status == "error"


# --- App and OpenAPI ------------------------------------------------------------


def test_openapi_documents_every_endpoint(client):
    spec = client.get("/openapi.json").json()
    assert set(spec["paths"]) == {
        "/api/auth/csrf",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/me",
        "/api/account/password",
        "/api/account/avatar",
        "/api/account/avatar/{name}",
        "/api/analyses/quota",
        "/api/analyses",
        "/api/analyses/{job_id}",
        "/api/history",
        "/api/history/{report_id}",
        "/api/history/{report_id}/entry",
        "/api/projects",
        "/api/projects/{project_id}",
        "/api/analytics",
        "/api/health",
        "/api/limits",
    }
    assert set(spec["components"]["securitySchemes"]) == {"sessionCookie", "csrfToken"}
    post = spec["paths"]["/api/analyses"]["post"]
    assert {"200", "202", "401", "403", "422", "429"} <= set(post["responses"])
    assert client.get("/docs").status_code == 200
    # Without a built frontend, / points to the docs (the pages are in frontend/).
    assert client.get("/").json()["docs"] == "/docs"


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "ok"}


def test_limits_are_public(make_client):
    client = make_client(daily_analysis_limit=7)
    assert client.get("/api/limits").json() == {"daily_limit": 7, "max_video_seconds": 3 * 3600}


def test_app_refuses_to_start_without_mysql(tmp_path):
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app(make_settings(tmp_path))
