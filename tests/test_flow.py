"""The whole flow with fake YouTube and LLM: branches, cache, retries, errors."""

import pytest

from app.config import Settings
from app.core.errors import AnalysisError
from app.core.prompts import PROMPT_VERSION
from app.services.analysis import analyze
from tests.conftest import VIDEO_ID, make_notes, make_summary, make_transcript, make_video

URL = f"https://youtu.be/{VIDEO_ID}"


def settings(tmp_path, max_seconds=3 * 3600, **chunking):
    return Settings(
        llm_model="gpt-5.4-mini",
        llm_reasoning_effort="low",
        youtube_api_key=None,
        max_video_seconds=max_seconds,
        data_dir=tmp_path,
        **chunking,
    )


def run(stores, tmp_path, url=URL, language="it", fmt="md", **kw):
    report_store, transcript_store = stores
    return analyze(
        url,
        language,
        fmt,
        settings=settings(tmp_path, **kw),
        report_store=report_store,
        transcript_store=transcript_store,
        retry_wait=0,
    )


def test_new_video_produces_complete_report(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube()
    llm = fake_llm(make_summary(starts=(400, 3, 128)))

    result = run(stores, tmp_path)

    report = result.report
    assert not result.from_cache
    assert report["video"]["title"] == "Test video"
    assert report["video"]["duration_seconds"] == 12 * 60  # from the transcript
    assert report["summary"]["language"] == "it"
    assert report["meta"]["prompt_version"] == PROMPT_VERSION
    assert report["meta"]["metadata_source"] == "oembed"
    assert report["meta"]["input_tokens"] == 1000
    # timestamps snapped to the 30 s markers and sorted
    assert [s["start_seconds"] for s in report["summary"]["sections"]] == [0, 120, 390]
    assert "## Sintesi" in result.output
    assert f"[2:00](https://www.youtube.com/watch?v={VIDEO_ID}&t=120s)" in result.output
    assert (yt.metadata_calls, yt.transcript_calls, llm.calls) == (1, 1, 1)
    assert "Italian" in llm.prompts[0][0]
    assert "[0:30]" in llm.prompts[0][1]


def test_second_request_comes_from_cache(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube()
    llm = fake_llm()
    run(stores, tmp_path)

    result = run(stores, tmp_path, fmt="html")

    assert result.from_cache
    assert result.output.startswith("<!DOCTYPE html>")
    assert (yt.metadata_calls, yt.transcript_calls, llm.calls) == (1, 1, 1)


def test_other_language_reuses_saved_transcript(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube()
    llm = fake_llm()
    run(stores, tmp_path, language="it")

    result = run(stores, tmp_path, language="en")

    assert not result.from_cache
    assert result.report["summary"]["language"] == "en"
    assert yt.transcript_calls == 1  # RNF-11: transcript downloaded once
    assert llm.calls == 2
    assert "English" in llm.prompts[1][0]


def test_invalid_output_is_retried(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube()
    russian = make_summary(title_suffix=" обратно")
    llm = fake_llm(russian, make_summary(key_points=1), make_summary())

    result = run(stores, tmp_path)

    assert llm.calls == 3
    assert "обратно" not in result.output


def test_llm_failing_every_time_gives_summary_failed(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube()
    llm = fake_llm(RuntimeError("API down"))

    with pytest.raises(AnalysisError) as exc:
        run(stores, tmp_path)

    assert exc.value.code == "summary_failed"
    assert llm.calls == 3
    assert stores[0].items == {}  # no partial report in cache


def test_youtube_block_is_not_retried(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube(transcript_error=AnalysisError("youtube_blocked"))
    llm = fake_llm()

    with pytest.raises(AnalysisError) as exc:
        run(stores, tmp_path)

    assert exc.value.code == "youtube_blocked"
    assert yt.transcript_calls == 1  # definitive: no second request to YouTube
    assert llm.calls == 0


def test_network_error_is_retried(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube(transcript_error=AnalysisError("youtube_unavailable", retryable=True))
    fake_llm()

    with pytest.raises(AnalysisError) as exc:
        run(stores, tmp_path)

    assert exc.value.code == "youtube_unavailable"
    assert yt.transcript_calls == 2


def test_too_long_video_stops_before_llm(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(minutes=20))
    llm = fake_llm()

    with pytest.raises(AnalysisError) as exc:
        run(stores, tmp_path, max_seconds=15 * 60)

    assert exc.value.code == "video_too_long"
    assert llm.calls == 0


def test_too_long_from_metadata_stops_before_transcript(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube(metadata=make_video(duration=4 * 3600))
    fake_llm()

    with pytest.raises(AnalysisError) as exc:
        run(stores, tmp_path)

    assert exc.value.code == "video_too_long"
    assert "3 ore" in exc.value.message("it")
    assert yt.transcript_calls == 0


def test_invalid_url_stops_immediately(stores, tmp_path, fake_youtube, fake_llm):
    yt = fake_youtube()

    with pytest.raises(AnalysisError) as exc:
        run(stores, tmp_path, url="https://example.com/abcdefghijk")

    assert exc.value.code == "invalid_url"
    assert yt.metadata_calls == 0


def test_low_speech_video_uses_short_prompt(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(minutes=1, words_per_segment=2))
    llm = fake_llm(make_summary(starts=(0,), key_points=0))

    result = run(stores, tmp_path)

    assert result.report["meta"]["low_speech"] is True
    assert "little speech" in llm.prompts[0][1]
    assert "poco parlato" in result.output


def test_auto_generated_subtitles_are_flagged(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(is_generated=True))
    fake_llm()

    result = run(stores, tmp_path)

    assert result.report["meta"]["transcript_auto_generated"] is True
    assert "generati automaticamente" in result.output


# --- Phase 4: Map-Reduce on long transcripts ("multi" branch) ---------------------------

# make_transcript(60) is ~20k tokens: with chunks of 4000 tokens it becomes 6 chunks.
LONG = {"chunk_max_tokens": 4000}
# One section about every 10 minutes: at least one in each of the 6 chunks.
COVERING = make_summary(starts=tuple(range(0, 3600, 600)))


@pytest.mark.parametrize("concurrency", [1, 3])
def test_long_video_uses_map_reduce(stores, tmp_path, fake_youtube, fake_llm, concurrency):
    fake_youtube(transcript=make_transcript(60))
    llm = fake_llm(COVERING, delay=0.01)

    result = run(stores, tmp_path, map_concurrency=concurrency, **LONG)

    assert llm.notes_calls == 6  # one call per chunk
    assert llm.calls == 1  # one combine call
    combine_prompt = llm.prompts[-1][1]
    assert f"PART {llm.notes_calls} " in combine_prompt
    assert result.report["meta"]["input_tokens"] == 1000 * (llm.notes_calls + 1)
    assert llm.max_in_flight <= concurrency
    if concurrency > 1:
        assert llm.max_in_flight > 1  # the chunks really ran in parallel
    # Section starts are snapped to the starts of the chunk notes.
    starts = [s["start_seconds"] for s in result.report["summary"]["sections"]]
    assert starts == sorted(starts) and starts[0] == 0


def test_short_video_does_not_use_map_reduce(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube()
    llm = fake_llm()
    run(stores, tmp_path, **LONG)
    assert (llm.notes_calls, llm.calls) == (0, 1)


def test_invalid_chunk_notes_are_retried(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(60))
    bad = make_notes(title="")  # empty title -> ValueError -> retry
    llm = fake_llm(COVERING, notes=[bad, make_notes()])
    run(stores, tmp_path, map_concurrency=1, **LONG)
    # 6 chunks; sequential map: chunk 1 is asked twice, every other chunk once.
    assert llm.notes_calls == 7
    assert llm.calls == 1


@pytest.mark.parametrize("concurrency", [1, 3])
def test_chunk_failing_every_time_gives_summary_failed(
    stores, tmp_path, fake_youtube, fake_llm, concurrency
):
    fake_youtube(transcript=make_transcript(60))
    llm = fake_llm(notes=[RuntimeError("LLM down")])
    with pytest.raises(AnalysisError) as err:
        run(stores, tmp_path, map_concurrency=concurrency, **LONG)
    assert err.value.code == "summary_failed"
    assert llm.calls == 0  # combine never runs
    assert stores[0].get(VIDEO_ID, "it", PROMPT_VERSION) is None  # nothing saved


def test_summary_missing_a_part_is_retried(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(60))
    partial = make_summary(starts=(0, 600, 1200))  # nothing in the last parts
    llm = fake_llm(partial, COVERING)
    result = run(stores, tmp_path, **LONG)
    assert llm.calls == 2  # combine asked again
    assert len(result.report["summary"]["sections"]) == 6


# --- Phase 5: history ---------------------------------------------------------


def run_as(user_id, stores, history, tmp_path, **kw):
    report_store, transcript_store = stores
    return analyze(
        URL,
        "it",
        "md",
        user_id=user_id,
        settings=settings(tmp_path),
        report_store=report_store,
        transcript_store=transcript_store,
        history_store=history,
        retry_wait=0,
    )


def test_new_and_cached_reports_go_to_the_users_history(stores, tmp_path, fake_youtube, fake_llm):
    from app.db.stores import InMemoryHistoryStore

    fake_youtube()
    llm = fake_llm()
    history = InMemoryHistoryStore()

    first = run_as(1, stores, history, tmp_path)
    second = run_as(2, stores, history, tmp_path)  # same video, another user: from the cache

    assert first.in_history and second.in_history
    assert second.from_cache and second.report_id == first.report_id
    assert history.entries == [(1, first.report_id), (2, first.report_id)]
    assert llm.calls == 1


def test_anonymous_request_has_no_history(stores, tmp_path, fake_youtube, fake_llm):
    from app.db.stores import InMemoryHistoryStore

    fake_youtube()
    fake_llm()
    history = InMemoryHistoryStore()

    result = run_as(None, stores, history, tmp_path)

    assert not result.in_history
    assert history.entries == []


def test_history_failure_still_returns_the_report(stores, tmp_path, fake_youtube, fake_llm):
    class BrokenHistory:
        def add(self, user_id, report_id):
            raise RuntimeError("database down")

    fake_youtube()
    fake_llm()

    result = run_as(1, stores, BrokenHistory(), tmp_path)

    assert not result.in_history
    assert result.output.startswith("# Test video")
    assert result.report_id  # the report itself was saved before the failure
