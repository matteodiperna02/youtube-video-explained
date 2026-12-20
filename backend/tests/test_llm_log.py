"""Log of every analysis and every LLM call (TODO item 1).

The OpenAI client is replaced one level below `call_llm_structured` (not with
`FakeLLM`), so these tests go through the real logging code. No network, no cost.
"""

from datetime import UTC, date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.cli.main import main
from app.config import Settings
from app.core.errors import AnalysisError
from app.core.schemas import Summary
from app.db.models import AnalysisRun, LlmCall, LlmCallPayload, utcnow
from app.services import llm_log
from app.services.analysis import analyze
from app.services.backend import sql_backend
from app.services.jobs import JobService
from app.services.llm_log import RunStart, day_folder, file_slug
from app.utils.call_llm import LLMError, call_llm_structured, cost_usd
from tests.conftest import VIDEO_ID, make_notes, make_summary, make_transcript

URL = f"https://youtu.be/{VIDEO_ID}"
SNAPSHOT = "gpt-5.4-mini-2026-03-17"
# 1000 input tokens (400 cached), 200 output tokens (50 reasoning) on gpt-5.4-mini.
CALL_COST = (600 * 0.75 + 400 * 0.075 + 200 * 4.50) / 1e6


# --- Fake OpenAI client -----------------------------------------------------------


def response(parsed=None, *, status="completed", text=None, refusal=None, n=1):
    output = []
    if refusal:
        output = [SimpleNamespace(content=[SimpleNamespace(type="refusal", refusal=refusal)])]
    return SimpleNamespace(
        id=f"resp_{n}",
        model=SNAPSHOT,
        status=status,
        incomplete_details=SimpleNamespace(reason="max_output_tokens")
        if status != "completed"
        else None,
        usage=SimpleNamespace(
            input_tokens=1000,
            output_tokens=200,
            input_tokens_details=SimpleNamespace(cached_tokens=400),
            output_tokens_details=SimpleNamespace(reasoning_tokens=50),
        ),
        output_text=text if text is not None else (parsed.model_dump_json() if parsed else ""),
        output_parsed=parsed,
        output=output,
    )


class FakeOpenAI:
    """`responses.parse` answers from `summaries` (Summary) or `notes` (ChunkNotes), in
    order; an item may be a response object, a model, or an exception to raise."""

    def __init__(self, summaries=(), notes=()):
        self.summaries = list(summaries) or [make_summary()]
        self.notes = list(notes)
        self.count = {"Summary": 0, "ChunkNotes": 0}
        self.responses = self
        self.with_raw_response = SimpleNamespace(parse=lambda **kw: Raw(self.parse(**kw)))

    def parse(self, *, text_format, **kwargs):
        name = text_format.__name__
        self.count[name] += 1
        answers = self.summaries if text_format is Summary else (self.notes or [make_notes()])
        answer = answers[min(self.count[name], len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, SimpleNamespace):
            return answer
        return response(answer.model_copy(deep=True), n=sum(self.count.values()))


class Raw:
    """What `with_raw_response.parse` returns: `.parse()` gives the response."""

    def __init__(self, response):
        self.response = response

    def parse(self):
        return self.response


class FakeAsyncOpenAI:
    def __init__(self, sync: FakeOpenAI):
        self.sync = sync
        self.responses = self
        self.with_raw_response = self

    def __call__(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def parse(self, **kwargs):
        return Raw(self.sync.parse(**kwargs))


@pytest.fixture
def openai(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "gpt-5.4-mini")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")

    def install(**kwargs):
        client = FakeOpenAI(**kwargs)
        monkeypatch.setattr("app.utils.call_llm._get_client", lambda: client)
        monkeypatch.setattr("app.utils.call_llm.AsyncOpenAI", FakeAsyncOpenAI(client))
        return client

    return install


def make_settings(tmp_path, **kw) -> Settings:
    return Settings(
        llm_model="gpt-5.4-mini",
        llm_reasoning_effort="low",
        youtube_api_key=None,
        max_video_seconds=3 * 3600,
        data_dir=tmp_path,
        **kw,
    )


def run_analysis(db, tmp_path, url=URL, user_id=None, **kw):
    return analyze(
        url,
        "it",
        "json",
        user_id=user_id,
        settings=make_settings(tmp_path, **kw),
        backend=sql_backend(db),
        retry_wait=0,
    )


def runs(db) -> list[AnalysisRun]:
    with db() as s:
        return list(s.scalars(select(AnalysisRun).order_by(AnalysisRun.started_at)))


def calls(db) -> list[LlmCall]:
    with db() as s:
        return list(s.scalars(select(LlmCall).order_by(LlmCall.id)))


def payload(db, call_id) -> LlmCallPayload | None:
    with db() as s:
        return s.get(LlmCallPayload, call_id)


def start(**kw) -> RunStart:
    defaults = {
        "source": "cli",
        "language": "it",
        "model": "gpt-5.4-mini",
        "reasoning_effort": "low",
        "prompt_version": "v2",
        "app_version": "test",
    }
    return RunStart(**{**defaults, **kw})


# --- One call ------------------------------------------------------------------------


def test_cost_counts_cached_tokens_at_their_price():
    assert cost_usd("gpt-5.4-mini", 1000, 400, 200) == round(CALL_COST, 6)
    assert cost_usd("gpt-5.4-mini", 1000, 0, 200) == round((750 + 900) / 1e6, 6)
    assert cost_usd("unknown-model", 1000, 0, 200) is None


def test_successful_call_is_logged_with_everything(db, openai):
    openai()
    log = sql_backend(db).llm_log
    run = llm_log.start_run(log, start())
    with llm_log.run_scope(run):
        summary, usage = call_llm_structured(
            "USER PROMPT with transcript", Summary, system="SYSTEM PROMPT", step="summarize_whole"
        )
    assert usage.call_id is not None
    assert "call_id" not in usage.model_dump()  # never in the report

    [call] = calls(db)
    assert call.run_id == run.run_id
    assert (call.seq, call.step, call.chunk_index, call.attempt) == (1, "summarize_whole", None, 1)
    assert (call.model, call.response_model, call.reasoning_effort) == (
        "gpt-5.4-mini",
        SNAPSHOT,
        "low",
    )
    assert (call.status, call.error, call.response_id, call.output_schema) == (
        "ok",
        None,
        "resp_1",
        "Summary",
    )
    assert (call.input_tokens, call.cached_input_tokens) == (1000, 400)
    assert (call.output_tokens, call.reasoning_tokens) == (200, 50)
    assert float(call.cost_usd) == pytest.approx(CALL_COST)
    assert call.max_output_tokens == 16000
    assert call.finished_at >= call.started_at and call.duration_ms >= 0

    p = payload(db, call.id)
    assert p.system_prompt == "SYSTEM PROMPT"
    assert p.user_prompt == "USER PROMPT with transcript"
    assert Summary.model_validate_json(p.response_text) == summary

    [r] = runs(db)
    assert (r.status, r.calls, r.input_tokens, r.output_tokens) == ("running", 1, 1000, 200)
    assert float(r.cost_usd) == pytest.approx(CALL_COST)


def test_incomplete_refused_and_api_errors_are_logged(db, openai):
    openai(
        summaries=[
            response(status="incomplete", text='{"tldr": "cut'),
            response(refusal="I can't help with that."),
            TimeoutError("read timeout"),
        ]
    )
    log = sql_backend(db).llm_log
    with llm_log.run_scope(llm_log.start_run(log, start())):
        for _ in range(3):
            with pytest.raises((LLMError, TimeoutError)):
                call_llm_structured("p", Summary, step="summarize_whole")

    incomplete, refused, api_error = calls(db)
    assert incomplete.status == "incomplete" and "max_output_tokens" in incomplete.error
    assert payload(db, incomplete.id).response_text == '{"tldr": "cut'
    assert incomplete.output_tokens == 200  # paid even if unusable
    assert refused.status == "refused"
    assert payload(db, refused.id).response_text == "I can't help with that."
    assert api_error.status == "api_error" and "read timeout" in api_error.error
    # No answer: no tokens and nothing billed, so the total of the run stays known
    assert api_error.response_id is None and float(api_error.cost_usd) == 0
    assert payload(db, api_error.id).response_text is None
    assert [c.attempt for c in (incomplete, refused, api_error)] == [1, 2, 3]
    [r] = runs(db)
    assert (r.calls, r.input_tokens) == (3, 2000)  # the API error had no usage


def test_call_outside_a_run_is_logged_only_with_a_standalone_log(db, openai):
    openai()
    call_llm_structured("p", Summary)  # no run, no log: nothing written, no error
    assert calls(db) == []
    with llm_log.standalone_log(sql_backend(db).llm_log):
        call_llm_structured("p", Summary)
    [call] = calls(db)
    assert (call.run_id, call.step, call.seq, call.attempt) == (None, "manual", 1, 1)


def test_payloads_can_be_turned_off(db, openai):
    openai()
    log = sql_backend(db, llm_log_payloads=False).llm_log
    with llm_log.run_scope(llm_log.start_run(log, start())):
        call_llm_structured("p", Summary)
    [call] = calls(db)
    assert call.input_tokens == 1000
    assert payload(db, call.id) is None


def test_large_prompt_is_stored_whole(db, openai):
    """MySQL TEXT stops at 64 KB: the payload columns are MEDIUMTEXT."""
    openai()
    prompt = "parola è " * 25_000  # ~225 KB in UTF-8
    with llm_log.run_scope(llm_log.start_run(sql_backend(db).llm_log, start())):
        call_llm_structured(prompt, Summary)
    assert payload(db, calls(db)[0].id).user_prompt == prompt


# --- Whole analyses ---------------------------------------------------------------------


def test_rejected_answer_is_logged_and_counted_in_the_real_cost(db, tmp_path, fake_youtube, openai):
    fake_youtube()
    openai(summaries=[make_summary(key_points=1), make_summary()])  # 1 key point: invalid

    result = run_analysis(db, tmp_path)

    first, second = calls(db)
    assert (first.status, first.attempt) == ("rejected", 1)
    assert "key points" in first.error
    assert (second.status, second.attempt, second.seq) == ("ok", 2, 2)
    [r] = runs(db)
    assert (r.status, r.source, r.youtube_id, r.video_title) == (
        "done",
        "cli",
        VIDEO_ID,
        "Test video",
    )
    assert (r.path, r.chunks, r.video_duration_seconds) == ("single", 1, 12 * 60)
    assert str(r.report_id) == str(result.report_id)
    assert r.calls == 2
    assert float(r.cost_usd) == pytest.approx(2 * CALL_COST, abs=1e-6)  # the real spending
    assert r.finished_at is not None and r.duration_ms >= 0
    assert (r.model, r.reasoning_effort, r.prompt_version) == ("gpt-5.4-mini", "low", "v2")


@pytest.mark.parametrize("concurrency", [1, 4])
def test_map_reduce_calls_have_chunk_and_attempt(db, tmp_path, fake_youtube, openai, concurrency):
    fake_youtube(transcript=make_transcript(60))
    covering = make_summary(starts=tuple(range(0, 3600, 600)))
    bad = make_notes(title="")  # rejected: empty section title
    openai(summaries=[covering], notes=[bad, make_notes()])

    run_analysis(db, tmp_path, chunk_max_tokens=4000, map_concurrency=concurrency)

    rows = calls(db)
    assert [c.seq for c in rows] == list(range(1, 9))  # 6 chunks + 1 retry + combine
    maps = [c for c in rows if c.step == "map"]
    assert sorted({c.chunk_index for c in maps}) == list(range(6))
    rejected = [c for c in maps if c.status == "rejected"]
    assert len(rejected) == 1 and rejected[0].attempt == 1
    retried = [c for c in maps if c.chunk_index == rejected[0].chunk_index and c.status == "ok"]
    assert [c.attempt for c in retried] == [2]
    assert rows[-1].step == "combine" and rows[-1].status == "ok"
    [r] = runs(db)
    assert (r.status, r.path, r.chunks, r.calls) == ("done", "map_reduce", 6, 8)


def test_cached_report_from_the_cli_is_a_run_with_no_calls(db, tmp_path, fake_youtube, openai):
    fake_youtube()
    openai()
    run_analysis(db, tmp_path)
    run_analysis(db, tmp_path)
    first, second = runs(db)
    assert (first.status, second.status) == ("done", "cached")
    assert (second.calls, float(second.cost_usd)) == (0, 0)
    assert second.report_id == first.report_id
    assert second.video_title == "Test video" and second.path is None
    assert len(calls(db)) == 1


def test_failed_analyses_keep_the_error(db, tmp_path, fake_youtube, openai, monkeypatch):
    fake_youtube()
    openai(summaries=[make_summary(key_points=1)])  # always invalid
    with pytest.raises(AnalysisError):
        run_analysis(db, tmp_path)
    with pytest.raises(AnalysisError):
        run_analysis(db, tmp_path, url="https://example.com/not-youtube")

    def boom(*a, **kw):
        raise KeyError("bug")

    monkeypatch.setattr("app.core.nodes.render_report", boom)
    openai()
    with pytest.raises(KeyError):
        run_analysis(db, tmp_path, url="https://youtu.be/aircAruvnKk")

    failed, bad_url, crashed = runs(db)
    assert (failed.status, failed.error_code, failed.calls) == ("error", "summary_failed", 3)
    assert [c.status for c in calls(db)][:3] == ["rejected"] * 3
    assert (bad_url.error_code, bad_url.youtube_id, bad_url.calls) == ("invalid_url", None, 0)
    assert crashed.error_code == "internal_error" and "bug" in crashed.error_detail


def test_a_broken_log_never_breaks_the_analysis(db, tmp_path, fake_youtube, openai, caplog):
    class BrokenLog:
        def __getattr__(self, name):
            def fail(*args, **kwargs):
                raise RuntimeError("disk full")

            return fail

    fake_youtube()
    openai(summaries=[make_summary(key_points=1), make_summary()])
    backend = sql_backend(db)
    backend.llm_log = BrokenLog()
    result = analyze(
        URL, "it", "json", settings=make_settings(tmp_path), backend=backend, retry_wait=0
    )
    assert result.report["summary"]["tldr"]
    assert "LLM log: could not" in caplog.text


def test_log_off_writes_nothing(db, tmp_path, fake_youtube, openai):
    fake_youtube()
    openai()
    backend = sql_backend(db, llm_log=False)
    analyze(URL, "it", "json", settings=make_settings(tmp_path), backend=backend, retry_wait=0)
    assert runs(db) == [] and calls(db) == []


# --- Web -------------------------------------------------------------------------------


def test_web_runs_have_source_job_and_cache_hits(db, tmp_path, fake_youtube, openai):
    fake_youtube()
    openai()
    backend = sql_backend(db)
    jobs = JobService(make_settings(tmp_path), backend)
    ada = backend.users.create("ada@example.com", "hash").id
    bob = backend.users.create("bob@example.com", "hash").id

    sub = jobs.submit(ada, URL, "it")
    jobs.run(sub.job.id)
    cached = jobs.submit(bob, URL, "it")  # served from the cache, no job
    assert cached.job is None

    new, hit = runs(db)
    assert (new.source, new.job_id, new.user_id, new.status) == ("web", sub.job.id, ada, "done")
    assert (hit.source, hit.job_id, hit.user_id, hit.status) == ("web", None, bob, "cached")
    assert hit.report_id == new.report_id and hit.calls == 0
    assert hit.video_title == "Test video" and hit.finished_at is not None


# --- Retention --------------------------------------------------------------------------


def test_purge_deletes_old_payloads_and_keeps_the_numbers(db, openai):
    openai()
    log = sql_backend(db).llm_log
    with llm_log.run_scope(llm_log.start_run(log, start())):
        call_llm_structured("p", Summary)
    assert llm_log.purge_payloads(log, utcnow() - timedelta(days=30)) == 0
    assert llm_log.purge_payloads(log, utcnow() + timedelta(seconds=1)) == 1
    [call] = calls(db)
    assert payload(db, call.id) is None and call.input_tokens == 1000
    with db() as s:
        assert s.scalar(select(func.count()).select_from(AnalysisRun)) == 1


# --- Files (no MySQL) ---------------------------------------------------------------------


def md_files(root) -> list[Path]:
    return sorted(Path(root).glob("*/*.md"))


def test_every_analysis_is_a_markdown_file_too(db, tmp_path, fake_youtube, openai):
    fake_youtube()
    openai(summaries=[make_summary(key_points=1), make_summary()])
    logs = tmp_path / "logs"
    backend = sql_backend(db, logs_dir=logs)
    analyze(URL, "it", "json", settings=make_settings(tmp_path), backend=backend, retry_wait=0)
    analyze(URL, "it", "json", settings=make_settings(tmp_path), backend=backend, retry_wait=0)

    [r_new, r_cached] = runs(db)  # the database is written as before
    files = {f.read_text().split("| Run | `")[1][:36]: f for f in md_files(logs)}
    new, cached = files[r_new.id], files[r_cached.id]  # one file per analysis
    local = r_new.started_at.replace(tzinfo=UTC).astimezone()
    assert new.parent.name == day_folder(local.date())
    # Local hh-mm, then the title without spaces; the same video in the same minute: _2.
    names = {new.name, cached.name}
    stem = f"{local:%H-%M}_Test-video"
    assert names == {f"{stem}.md", f"{stem}_2.md"} or (
        new.name == f"{stem}.md" and cached.name.endswith("_Test-video.md")  # minute changed
    )
    text = new.read_text()
    assert text.startswith("# Analysis: Test video")
    for expected in (
        f"| Run | `{r_new.id}` |",
        "| Source | cli |",
        f"[{VIDEO_ID}](https://www.youtube.com/watch?v={VIDEO_ID}) Test video",
        "| Video length | 12:00 |",
        "| Model | gpt-5.4-mini (reasoning low) |",
        "| Outcome | done |",
        "| Path | single, 1 chunk |",
        "| LLM calls | 2 |",
        f"| Cost (all calls) | ${2 * CALL_COST:.6f} |",
        "## Call 1: summarize_whole, attempt 1: rejected",
        "- Reason: Invalid summary: 1 key points",
        "## Call 2: summarize_whole, attempt 2: ok",
        f"- Model: gpt-5.4-mini → {SNAPSHOT}",
        "- Response id: `resp_",
        "- Tokens: 1000 in (400 cached), 200 out (50 reasoning)",
        "### System prompt",
        "You summarize YouTube videos",
        "### User prompt",
        "TRANSCRIPT:",
        "### Response",
        '```json\n{"tldr"',
    ):
        assert expected in text, expected
    cached_text = cached.read_text()
    assert (
        "| Outcome | cached |" in cached_text
        and "No LLM calls (report from the cache)." in cached_text
    )


def test_markdown_log_of_map_reduce_and_errors(tmp_path, fake_youtube, openai, stores):
    """Without MySQL the Markdown files are the whole log."""
    fake_youtube(transcript=make_transcript(60))
    covering = make_summary(starts=tuple(range(0, 3600, 600)))
    openai(summaries=[covering], notes=[make_notes()])
    log = llm_log.MarkdownLlmLog(tmp_path / "logs")
    report_store, transcript_store = stores
    settings = make_settings(tmp_path, chunk_max_tokens=4000, map_concurrency=4)

    def run(url=URL):
        return analyze(
            url,
            "it",
            "json",
            settings=settings,
            report_store=report_store,
            transcript_store=transcript_store,
            log=log,
            retry_wait=0,
        )

    run()
    with pytest.raises(AnalysisError):
        run("https://example.com/nope")
    done, failed = md_files(tmp_path / "logs")
    text = done.read_text()
    assert "| Path | map_reduce, 6 chunks |" in text and "| LLM calls | 7 |" in text
    assert "## Call 7: combine, attempt 1: ok" in text
    assert text.count(", chunk ") == 6
    assert failed.name.endswith("_no-video.md")
    assert "| Outcome | error: `invalid_url`" in failed.read_text()


def test_markdown_log_options_and_fences(tmp_path):
    log = llm_log.MarkdownLlmLog(tmp_path, payloads=False)
    with llm_log.run_scope(llm_log.start_run(log, start(youtube_id=VIDEO_ID))):
        llm_log.record_call(step="map", chunk_index=0, **call_fields(user_prompt="secret"))
    [path] = md_files(tmp_path)
    text = path.read_text()
    assert "secret" not in text and "LLM_LOG_PAYLOADS=false" in text
    assert "| Outcome | running |" in text  # written while the analysis runs

    log = llm_log.MarkdownLlmLog(tmp_path / "fences")
    with llm_log.run_scope(llm_log.start_run(log, start())):
        llm_log.record_call(step="manual", chunk_index=None, **call_fields(user_prompt="a ``` b"))
    [path] = md_files(tmp_path / "fences")
    assert "````text\na ``` b\n````" in path.read_text()

    assert log.purge_payloads(utcnow() - timedelta(days=1)) == 0
    assert log.purge_payloads(utcnow() + timedelta(seconds=5)) == 1
    assert md_files(tmp_path / "fences") == []


def call_fields(**kw) -> dict:
    now = utcnow()
    fields = {
        "model": "gpt-5.4-mini",
        "response_model": SNAPSHOT,
        "reasoning_effort": "low",
        "max_output_tokens": 16000,
        "output_schema": None,
        "status": "ok",
        "error": None,
        "response_id": "resp_1",
        "input_tokens": 10,
        "cached_input_tokens": 0,
        "output_tokens": 5,
        "reasoning_tokens": 0,
        "cost_usd": 0.00001,
        "started_at": now,
        "finished_at": now,
        "duration_ms": 1,
        "system_prompt": "S",
        "user_prompt": "U",
        "response_text": "R",
    }
    return {**fields, **kw}


def test_a_failing_database_does_not_stop_the_markdown_file(db, tmp_path, fake_youtube, openai):
    class BrokenLog:
        def __getattr__(self, name):
            def fail(*args, **kwargs):
                raise RuntimeError("database down")

            return fail

    fake_youtube()
    openai(summaries=[make_summary(key_points=1), make_summary()])
    log = llm_log.CompositeLlmLog(BrokenLog(), llm_log.MarkdownLlmLog(tmp_path / "logs"))
    backend = sql_backend(db, llm_log=False)
    backend.llm_log = log
    analyze(URL, "it", "json", settings=make_settings(tmp_path), backend=backend, retry_wait=0)
    [path] = md_files(tmp_path / "logs")
    text = path.read_text()
    assert "| Outcome | done |" in text and "attempt 1: rejected" in text


def test_settings_put_the_logs_in_the_backend_folder(monkeypatch, tmp_path):
    from app.config import BACKEND_ROOT
    from app.services.backend import open_backend

    monkeypatch.delenv("LOGS_DIR", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert Settings.from_env().logs_dir == BACKEND_ROOT / "app" / "logs"
    monkeypatch.setenv("LOGS_DIR", str(tmp_path / "x"))
    settings = Settings.from_env()
    assert isinstance(open_backend(settings).llm_log, llm_log.MarkdownLlmLog)
    monkeypatch.setenv("LLM_LOG", "false")
    assert open_backend(Settings.from_env()).llm_log is None


# --- CLI ----------------------------------------------------------------------------------


def test_cli_logs_list_show_and_purge(db, tmp_path, fake_youtube, openai, capsys, monkeypatch):
    monkeypatch.setattr("app.cli.main.OUTPUT_DIR", tmp_path / "output")
    fake_youtube()
    openai(summaries=[make_summary(key_points=1), make_summary()])
    settings = make_settings(tmp_path)
    backend = sql_backend(db)

    def cli(*args):
        code = main(list(args), settings=settings, backend=backend)
        out, err = capsys.readouterr()
        return code, out, err

    assert cli("analyze", "--url", URL)[0] == 0
    code, out, _ = cli("logs")
    assert code == 0 and "Test video" in out and "done" in out
    run_id = out.splitlines()[1].split()[0]

    code, out, _ = cli("logs", "show", run_id)
    assert code == 0
    assert "#1 summarize_whole, attempt 1: rejected" in out
    assert "#2 summarize_whole, attempt 2: ok" in out
    assert "400 cached" in out and SNAPSHOT in out
    assert "USER PROMPT" not in out

    code, out, _ = cli("logs", "show", run_id, "--full")
    assert "--- SYSTEM PROMPT ---" in out and "You summarize YouTube videos" in out
    assert "--- USER PROMPT ---" in out and "TRANSCRIPT:" in out
    assert "--- RESPONSE ---" in out and '"tldr"' in out

    code, out, _ = cli("logs", "purge", "--days", "0")
    assert code == 0 and "2 calls" in out
    code, out, _ = cli("logs", "show", run_id, "--full")
    assert "prompts and response not kept" in out

    code, _, err = cli("logs", "show", "nope")
    assert code == 1 and "No single run" in err
    assert cli("logs", "--status", "error")[1].startswith("No analyses")


def test_file_names_and_day_folders_sort_newest_first():
    assert file_slug("Teoria patente B | Lezione#1 - La classificazione dei veicoli") == (
        "Teoria-patente-B-Lezione-1-La-classificazione-dei-veicoli"
    )
    assert file_slug("Perché l'IA? 🤖  snake_case / a:b") == "Perché-l-IA-snake-case-a-b"
    assert file_slug("???") == "video" and len(file_slug("x" * 300)) == 80
    days = [date(2026, 12, 17), date(2026, 12, 18), date(2027, 1, 1), date(2026, 1, 1)]
    names = [day_folder(d) for d in days]
    assert names[0] == "26678_2026-12-17"
    # Sorted A→Z by name (VS Code, Finder) = newest day first.
    assert sorted(names) == [day_folder(d) for d in sorted(days, reverse=True)]


def test_markdown_file_is_renamed_when_the_title_arrives(tmp_path):
    log = llm_log.MarkdownLlmLog(tmp_path)
    run = llm_log.start_run(log, start(youtube_id=VIDEO_ID))
    [path] = md_files(tmp_path)
    assert path.name.endswith(f"_{VIDEO_ID}.md")
    with llm_log.run_scope(run):
        llm_log.note_video("Un video: prova")
    [path] = md_files(tmp_path)  # the old name is gone
    assert path.name.endswith("_Un-video-prova.md")
    llm_log.finish_run(run, "done", video_title="Un video: prova")
    assert md_files(tmp_path) == [path]
