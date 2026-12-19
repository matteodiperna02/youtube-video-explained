"""Analytics of the logged-in user (TODO item 5): numbers from the analysis log."""

# ruff: noqa: F811 (pytest fixtures imported from test_api are used as parameters)

from datetime import UTC, date, datetime
from decimal import Decimal

from app.core.errors import AnalysisError
from app.db.models import AnalysisRun, User
from app.services.analytics import user_analytics
from tests.test_api import (  # noqa: F401 (fixtures)
    OTHER_ID,
    analyze,
    client,
    make_client,
    register,
)


def analytics(client, **params) -> dict:
    r = client.get("/api/analytics", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_new_cached_and_failed_analyses_are_counted(client, fake_youtube, fake_llm):
    yt = fake_youtube()
    fake_llm()
    register(client)
    job = analyze(client).json()
    assert client.get(f"/api/analyses/{job['job_id']}").json()["status"] == "done"
    assert analyze(client).status_code == 200  # the same report again: from the cache
    yt.transcript_error = AnalysisError("youtube_blocked")
    analyze(client, f"https://youtu.be/{OTHER_ID}")  # another video: no transcript

    a = analytics(client, period="7", tz="Europe/Rome")
    assert (a["new"], a["cached"], a["failed"]) == (1, 1, 1)
    assert a["videos"] == 1 and a["log_enabled"] is True
    # The fake LLM skips the log of the calls: the runs cost 0, the report keeps its cost
    assert a["saved_usd"] > 0 and a["avg_seconds"] is not None
    assert len(a["per_day"]) == 7 and a["days"] == 7
    today = a["per_day"][-1]
    assert (today["done"], today["cached"], today["error"]) == (1, 1, 1)
    assert today["date"] == a["end"]
    assert a["failures"] == [{"key": "youtube_blocked", "count": 1}]
    assert a["languages"] == [{"key": "it", "count": 2}]
    assert a["first_run_at"] is not None


def test_analytics_are_private(client, make_client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    analyze(client)

    other = make_client()
    register(other, "bob@example.com")
    a = analytics(other, period="all")
    assert (a["new"], a["cached"], a["failed"], a["cost_usd"]) == (0, 0, 0, 0)
    assert a["per_day"] == [] and a["start"] is None and a["first_run_at"] is None

    assert analyze(other).status_code == 200  # Ada's report, from the cache
    a = analytics(other)
    assert (a["new"], a["cached"], a["cost_usd"], a["input_tokens"]) == (0, 1, 0, 0)
    assert a["saved_usd"] > 0


def test_period_and_login_are_checked(client):
    assert client.get("/api/analytics").status_code == 401
    register(client)
    assert client.get("/api/analytics", params={"period": "12"}).status_code == 422
    a = analytics(client, tz="Not/AZone")  # unknown time zone: UTC
    assert a["days"] == 30 and len(a["per_day"]) == 30


def test_log_off_is_reported(make_client):
    client = make_client(llm_log=False)
    register(client)
    assert analytics(client)["log_enabled"] is False


def run(user_id, started_at, status="done", cost="0.01", **kw) -> AnalysisRun:
    return AnalysisRun(
        source="web",
        user_id=user_id,
        youtube_id=kw.pop("youtube_id", "dQw4w9WgXcQ"),
        language=kw.pop("language", "en"),
        prompt_version="v1",
        model="gpt-test",
        app_version="test",
        status=status,
        cost_usd=Decimal(cost),
        started_at=started_at,
        **kw,
    )


def test_days_follow_the_time_zone(db):
    with db() as s:
        user = User(email="ada@example.com", password_hash="x")
        s.add(user)
        s.flush()
        s.add_all(
            [
                # 23:30 UTC on 1 Dec is 00:30 on 2 Dec in Rome
                run(user.id, datetime(2026, 12, 1, 23, 30), duration_ms=4000),
                run(user.id, datetime(2026, 12, 2, 10, 0), duration_ms=6000, cost="0.03"),
                run(user.id, datetime(2026, 12, 2, 11, 0), "error", error_code="no_transcript"),
                run(user.id, datetime(2026, 12, 2, 12, 0), "running"),  # not finished: left out
                run(user.id, datetime(2026, 11, 1, 12, 0)),  # before the period
            ]
        )
        s.commit()
        user_id = user.id

    now = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)
    rome = user_analytics(db, user_id, days=7, tz="Europe/Rome", now=now)
    by_day = {d.date: (d.done, d.cached, d.error) for d in rome.per_day}
    assert by_day[date(2026, 12, 1)] == (0, 0, 0)
    assert by_day[date(2026, 12, 2)] == (2, 0, 1)
    assert (rome.start, rome.end) == (date(2026, 11, 27), date(2026, 12, 3))
    assert rome.new == 2 and rome.failed == 1 and rome.videos == 1
    assert rome.avg_seconds == 5.0 and rome.avg_cost_usd == Decimal("0.02")
    assert rome.failures == [("no_transcript", 1)]

    utc = user_analytics(db, user_id, days=7, now=now)
    assert {d.date: d.done for d in utc.per_day}[date(2026, 12, 1)] == 1

    everything = user_analytics(db, user_id, days=None, now=now)
    assert everything.start == date(2026, 11, 1) and everything.new == 3
    assert len(everything.per_day) == 33
