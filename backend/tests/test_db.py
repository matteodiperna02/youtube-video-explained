"""Repository layer on SQLite and, when available, on MySQL (see the `db` fixture)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import ReportRow, TranscriptRow, User, UserReport, Video, utcnow
from app.db.repositories import (
    HistoryRepository,
    SqlHistoryStore,
    SqlReportStore,
    SqlTranscriptStore,
    UserRepository,
)
from tests.conftest import VIDEO_ID, make_transcript, make_video

PV = "v2"


def make_report(video_id=VIDEO_ID, language="it", title="Test video", cost=0.0123):
    video = make_video(video_id).model_dump()
    video["title"] = title
    return {
        "video": video,
        "summary": {
            "language": language,
            "tldr": "Sintesi.",
            "key_points": ["a", "b", "c"],
            "sections": [{"title": "Uno", "start_seconds": 0, "content": "Testo."}],
            "conclusions": "Fine.",
        },
        "meta": {
            "transcript_language": "en",
            "transcript_auto_generated": False,
            "low_speech": False,
            "metadata_source": "oembed",
            "model": "gpt-5.4-mini",
            "prompt_version": PV,
            "input_tokens": 1000,
            "output_tokens": 200,
            "cost_usd": cost,
            "created_at": "2026-12-15T10:00:00+00:00",
        },
    }


def new_user(db, email="ada@example.com") -> int:
    return UserRepository(db).create(email, "hash").id


# --- Transcripts --------------------------------------------------------------


def test_transcript_round_trip(db):
    store = SqlTranscriptStore(db)
    assert store.get(VIDEO_ID) is None

    transcript = make_transcript(minutes=2, language_code="en", is_generated=True)
    store.save(transcript)

    assert store.get(VIDEO_ID) == transcript
    with db() as s:  # the video row is created even before the report exists
        assert s.scalar(select(Video.youtube_id)) == VIDEO_ID


def test_saving_the_same_transcript_twice_keeps_one_row(db):
    store = SqlTranscriptStore(db)
    store.save(make_transcript(minutes=1))
    store.save(make_transcript(minutes=2))

    assert store.get(VIDEO_ID).end_seconds == 120
    with db() as s:
        assert len(s.scalars(select(TranscriptRow)).all()) == 1


# --- Reports (cache) ----------------------------------------------------------


def test_report_cache_key_is_video_language_prompt(db):
    store = SqlReportStore(db)
    assert store.get(VIDEO_ID, "it", PV) is None

    report_id = store.save(make_report(), PV)

    cached = store.get(VIDEO_ID, "it", PV)
    assert cached.id == report_id
    assert cached.report == make_report()
    assert store.get(VIDEO_ID, "en", PV) is None
    assert store.get(VIDEO_ID, "it", "v1") is None
    assert store.save(make_report(language="en"), PV) != report_id


def test_saving_a_report_again_updates_it_and_the_video(db):
    store = SqlReportStore(db)
    SqlTranscriptStore(db).save(make_transcript())  # video row without metadata
    first = store.save(make_report(title="Old title"), PV)

    second = store.save(make_report(title="New title", cost=None), PV)

    assert second == first
    with db() as s:
        video = s.scalar(select(Video))
        row = s.scalar(select(ReportRow))
    assert (video.title, video.channel) == ("New title", "Test channel")
    assert row.cost_usd is None
    assert store.get(VIDEO_ID, "it", PV).report["video"]["title"] == "New title"


def test_report_columns_for_statistics(db):
    SqlReportStore(db).save(make_report(cost=0.012345), PV)
    with db() as s:
        row = s.scalar(select(ReportRow))
    assert (row.model, row.input_tokens, row.output_tokens) == ("gpt-5.4-mini", 1000, 200)
    assert row.cost_usd == Decimal("0.012345")


# --- History ------------------------------------------------------------------


def add_report(db, user_id, video_id=VIDEO_ID, title="Test video", language="it") -> int:
    report_id = SqlReportStore(db).save(make_report(video_id, language, title), PV)
    SqlHistoryStore(db).add(user_id, report_id)
    return int(report_id)


def test_history_is_most_recent_first_and_per_user(db):
    ada, bob = new_user(db), new_user(db, "bob@example.com")
    first = add_report(db, ada, "aaaaaaaaaaa", "First")
    second = add_report(db, ada, "bbbbbbbbbbb", "Second")
    add_report(db, bob, "ccccccccccc", "Bob's video")

    history = HistoryRepository(db).list(ada)

    assert [e.report_id for e in history] == [second, first]
    assert history[0].title == "Second" and history[0].language == "it"
    assert [e.title for e in HistoryRepository(db).list(bob)] == ["Bob's video"]


def test_asking_again_moves_the_entry_to_the_top_without_duplicates(db):
    ada = new_user(db)
    first = add_report(db, ada, "aaaaaaaaaaa")
    add_report(db, ada, "bbbbbbbbbbb")

    SqlHistoryStore(db).add(ada, str(first))

    history = HistoryRepository(db).list(ada)
    assert history[0].report_id == first
    assert len(history) == 2


def test_history_search_by_title(db):
    ada = new_user(db)
    add_report(db, ada, "aaaaaaaaaaa", "Neural Networks explained")
    add_report(db, ada, "bbbbbbbbbbb", "Cooking pasta")
    add_report(db, ada, "ccccccccccc", "100% free")

    repo = HistoryRepository(db)
    assert [e.title for e in repo.list(ada, search="NEURAL")] == ["Neural Networks explained"]
    assert [e.title for e in repo.list(ada, search="100%")] == ["100% free"]
    # LIKE wildcards are literal characters
    assert [e.title for e in repo.list(ada, search="%")] == ["100% free"]
    assert repo.list(ada, search="_") == []
    assert len(repo.list(ada, search="")) == 3


def test_a_user_opens_only_reports_in_their_history(db):
    ada, bob = new_user(db), new_user(db, "bob@example.com")
    report_id = add_report(db, ada)

    repo = HistoryRepository(db)
    assert repo.get_report(ada, report_id)["video"]["id"] == VIDEO_ID
    assert repo.get_report(bob, report_id) is None
    assert repo.get_report(ada, 999_999) is None


def test_removing_from_history_keeps_the_cached_report(db):
    ada = new_user(db)
    report_id = add_report(db, ada)

    repo = HistoryRepository(db)
    assert repo.remove(ada, report_id) is True
    assert repo.remove(ada, report_id) is False
    assert repo.list(ada) == []
    assert SqlReportStore(db).get(VIDEO_ID, "it", PV) is not None


def test_deleting_a_user_deletes_their_history(db):
    ada = new_user(db)
    add_report(db, ada)
    with db() as s, s.begin():
        s.delete(s.get(User, ada))
    with db() as s:
        assert s.scalars(select(UserReport)).all() == []
        assert s.scalar(select(ReportRow)) is not None


# --- Users and sessions -------------------------------------------------------


def test_email_is_unique(db):
    users = UserRepository(db)
    users.create("ada@example.com", "hash")
    with pytest.raises(IntegrityError):
        users.create("ada@example.com", "other")


def test_sessions_expire_and_can_be_deleted(db):
    users = UserRepository(db)
    ada = new_user(db)
    users.create_session(ada, "a" * 64, utcnow() + timedelta(days=1))
    users.create_session(ada, "b" * 64, utcnow() - timedelta(seconds=1))

    assert users.user_for_session("a" * 64).email == "ada@example.com"
    assert users.user_for_session("b" * 64) is None
    assert users.user_for_session("c" * 64) is None

    users.delete_session("a" * 64)
    assert users.user_for_session("a" * 64) is None
