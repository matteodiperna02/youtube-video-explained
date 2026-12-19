"""Progress of an analysis (TODO item 4): the real stages of the flow, for the job page."""

# ruff: noqa: F811 (pytest fixtures imported from test_api are used as parameters)

import pytest

from app.core.errors import AnalysisError
from app.core.progress import Progress, report
from app.services.analysis import analyze
from tests.conftest import make_notes, make_transcript
from tests.test_api import analyze as api_analyze
from tests.test_api import (  # noqa: F401 (fixtures)
    client,
    make_client,
    register,
)
from tests.test_flow import COVERING, LONG, URL, settings


def run(stores, tmp_path, progress, **kw):
    report_store, transcript_store = stores
    return analyze(
        URL,
        "it",
        "json",
        settings=settings(tmp_path, **kw),
        report_store=report_store,
        transcript_store=transcript_store,
        retry_wait=0,
        progress=progress,
    )


def stages(progress: Progress) -> list[str]:
    return [step["stage"] for step in progress.snapshot()["steps"]]


def test_short_video_goes_through_the_single_path(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    progress = Progress()
    run(stores, tmp_path, progress)
    snap = progress.snapshot()
    assert stages(progress) == ["metadata", "transcript", "summarize", "save"]
    assert snap["stage"] == "save"
    assert snap["chunks_total"] is None
    # oEmbed has no length: it comes from the transcript, and the page gets it.
    assert snap["video"] == {
        "title": "Test video",
        "channel": "Test channel",
        "duration_seconds": 720,
    }
    starts = [step["started_at"] for step in snap["steps"]]
    assert starts == sorted(starts) and all(t.tzinfo for t in starts)


@pytest.mark.parametrize("concurrency", [1, 3])
def test_long_video_counts_the_chunks(stores, tmp_path, fake_youtube, fake_llm, concurrency):
    fake_youtube(transcript=make_transcript(60))
    fake_llm(COVERING)
    progress = Progress()
    run(stores, tmp_path, progress, map_concurrency=concurrency, **LONG)
    snap = progress.snapshot()
    assert stages(progress) == ["metadata", "transcript", "map", "combine", "save"]
    assert (snap["chunks_done"], snap["chunks_total"]) == (6, 6)


def test_a_rejected_chunk_is_counted_once(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(60))
    fake_llm(COVERING, notes=[make_notes(title=""), make_notes()])  # chunk 1 retried
    progress = Progress()
    run(stores, tmp_path, progress, map_concurrency=1, **LONG)
    assert progress.snapshot()["chunks_done"] == 6


def test_a_failure_leaves_the_stage_where_it_stopped(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube(transcript_error=AnalysisError("no_transcript"))
    fake_llm()
    progress = Progress()
    with pytest.raises(AnalysisError):
        run(stores, tmp_path, progress)
    assert progress.snapshot()["stage"] == "transcript"


def test_cached_report_only_saves(stores, tmp_path, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    run(stores, tmp_path, None)  # first analysis, without a tracker
    progress = Progress()
    assert run(stores, tmp_path, progress).from_cache
    assert stages(progress) == ["save"]


def test_progress_errors_never_stop_an_analysis(stores, tmp_path, fake_youtube, fake_llm):
    class Broken(Progress):
        def start(self, *args, **kwargs):
            raise RuntimeError("progress bug")

    fake_youtube()
    fake_llm()
    assert run(stores, tmp_path, Broken()).report
    report(None, "start", "metadata")  # no tracker: nothing to do


def test_job_status_has_the_progress(client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    job = api_analyze(client).json()
    assert job["progress"] is None  # just created, not started yet
    r = client.get(f"/api/analyses/{job['job_id']}").json()
    assert r["status"] == "done"
    progress = r["progress"]
    assert [s["stage"] for s in progress["steps"]] == [
        "metadata",
        "transcript",
        "summarize",
        "save",
    ]
    assert progress["video"]["title"] == "Test video"
    assert progress["chunks_total"] is None and progress["chunks_done"] == 0


def test_failed_job_keeps_its_last_stage(client, fake_youtube, fake_llm):
    fake_youtube(transcript_error=AnalysisError("youtube_blocked"))
    fake_llm()
    register(client)
    job = api_analyze(client).json()
    r = client.get(f"/api/analyses/{job['job_id']}").json()
    assert r["status"] == "error"
    assert r["progress"]["stage"] == "transcript"
