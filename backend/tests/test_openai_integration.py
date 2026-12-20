"""The whole flow through the real `openai` SDK, with recorded responses (Phase 8.2).

The other tests replace `call_llm_structured` (or the client) with fakes. Here the real
`OpenAI` / `AsyncOpenAI` clients build the requests and parse the answers; only the
network is replaced by an `httpx.MockTransport` that replays bodies of `POST
/v1/responses` in the wire format of the Responses API (tests/fixtures/openai/). A change
of the SDK or of the API format that breaks our parsing, token counts or costs fails here.
"""

import copy
import json
from pathlib import Path

import httpx
import openai
import pytest
from sqlalchemy import select

from app.config import Settings
from app.db.models import AnalysisRun, LlmCall
from app.services.analysis import analyze
from app.services.backend import sql_backend
from app.utils import call_llm as llm_module
from app.utils.call_llm import LLMError, call_llm, cost_usd
from tests.conftest import make_notes, make_summary, make_transcript, make_video

FIXTURES = Path(__file__).parent / "fixtures" / "openai"
RECORDED = json.loads((FIXTURES / "summary_uyadgbs4AQY.json").read_text(encoding="utf-8"))
VIDEO = "uyadgbs4AQY"
URL = f"https://www.youtube.com/watch?v={VIDEO}"
MODEL = "gpt-5.4-mini"


def wire(
    text: str = "",
    *,
    status: str = "completed",
    refusal: str | None = None,
    tokens: tuple[int, int, int, int] = (1000, 0, 200, 0),
    n: int = 1,
) -> dict:
    """A Responses API body like the recorded one, with another output."""
    body = copy.deepcopy(RECORDED)
    body["id"] = f"resp_test_{n}"
    body["status"] = status
    body["incomplete_details"] = {"reason": "max_output_tokens"} if status == "incomplete" else None
    content = (
        {"type": "refusal", "refusal": refusal}
        if refusal
        else {"type": "output_text", "annotations": [], "logprobs": [], "text": text}
    )
    body["output"][1]["content"] = [content]
    inp, cached, out, reasoning = tokens
    body["usage"] = {
        "input_tokens": inp,
        "input_tokens_details": {"cached_tokens": cached},
        "output_tokens": out,
        "output_tokens_details": {"reasoning_tokens": reasoning},
        "total_tokens": inp + out,
    }
    return body


class Replay:
    """Answers `POST /v1/responses` in order, per output schema ("Summary", "ChunkNotes",
    or "text" for plain calls). An item is a body (dict) or an HTTP status code (int)."""

    def __init__(self, **queues):
        self.queues = {name: list(items) for name, items in queues.items()}
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.path.endswith("/responses")
        assert request.headers["authorization"] == "Bearer sk-test"
        body = json.loads(request.content)
        self.requests.append(body)
        name = body.get("text", {}).get("format", {}).get("name", "text")
        queue = self.queues[name]
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, int):
            error = {"error": {"message": "test", "type": "server_error", "code": None}}
            return httpx.Response(item, json=error)
        return httpx.Response(200, json=item)

    def of(self, name: str) -> list[dict]:
        return [r for r in self.requests if r.get("text", {}).get("format", {}).get("name") == name]


@pytest.fixture
def replay(monkeypatch):
    """replay(**queues) → the Replay serving the real SDK clients of call_llm."""
    monkeypatch.setenv("LLM_MODEL", MODEL)
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")

    def install(**queues):
        server = Replay(**queues)
        options = {"api_key": "sk-test", "base_url": "https://openai.test/v1", "max_retries": 0}
        sync = openai.OpenAI(
            **options, http_client=httpx.Client(transport=httpx.MockTransport(server))
        )
        monkeypatch.setattr(llm_module, "_get_client", lambda: sync)
        monkeypatch.setattr(
            llm_module,
            "AsyncOpenAI",
            lambda: openai.AsyncOpenAI(
                **options, http_client=httpx.AsyncClient(transport=httpx.MockTransport(server))
            ),
        )
        return server

    return install


def settings(tmp_path, **kw) -> Settings:
    return Settings(
        llm_model=MODEL,
        llm_reasoning_effort="low",
        youtube_api_key=None,
        max_video_seconds=3 * 3600,
        data_dir=tmp_path,
        **kw,
    )


def run(db, tmp_path, language="en", **kw):
    return analyze(
        URL,
        language,
        "json",
        settings=settings(tmp_path, **kw),
        backend=sql_backend(db),
        retry_wait=0,
    )


def llm_calls(db) -> list[LlmCall]:
    with db() as s:
        return list(s.scalars(select(LlmCall).order_by(LlmCall.id)))


def the_run(db) -> AnalysisRun:
    with db() as s:
        return s.scalars(select(AnalysisRun)).one()


# --- The complete flow -----------------------------------------------------------------


def test_recorded_answer_becomes_the_report(db, tmp_path, fake_youtube, replay):
    fake_youtube(transcript=make_transcript(13, video_id=VIDEO), metadata=make_video(VIDEO))
    server = replay(Summary=[RECORDED])

    result = run(db, tmp_path)

    # The request our code sends
    [request] = server.requests
    assert request["model"] == MODEL
    assert request["reasoning"] == {"effort": "low"}
    assert request["max_output_tokens"] == 16000
    assert "English" in request["instructions"]
    assert "[1:00]" in request["input"]  # the transcript with its time markers
    fmt = request["text"]["format"]
    assert (fmt["type"], fmt["name"], fmt["strict"]) == ("json_schema", "Summary", True)
    assert set(fmt["schema"]["properties"]) == {"tldr", "key_points", "sections", "conclusions"}

    # The answer parsed by the SDK, through our checks, into the report
    recorded = json.loads(RECORDED["output"][1]["content"][0]["text"])
    summary = result.report["summary"]
    assert summary["tldr"] == recorded["tldr"]
    assert summary["key_points"] == recorded["key_points"]
    assert [s["title"] for s in summary["sections"]] == [s["title"] for s in recorded["sections"]]
    assert [s["start_seconds"] for s in summary["sections"]] == [
        60,
        120,
        360,
    ]  # nearest 30 s markers
    meta = result.report["meta"]
    assert (meta["input_tokens"], meta["output_tokens"]) == (3167, 999)
    assert meta["cost_usd"] == pytest.approx(cost_usd(MODEL, 3167, 0, 999))

    # The log: one call, with the model snapshot and the id of the answer
    [call] = llm_calls(db)
    assert (call.status, call.step, call.output_schema) == ("ok", "summarize_whole", "Summary")
    assert (call.response_model, call.response_id) == (RECORDED["model"], RECORDED["id"])
    assert (call.input_tokens, call.output_tokens, call.reasoning_tokens) == (3167, 999, 128)
    run_row = the_run(db)
    assert (run_row.status, run_row.path, run_row.calls) == ("done", "single", 1)
    assert float(run_row.cost_usd) == pytest.approx(float(call.cost_usd))


def test_long_video_goes_through_the_async_client(db, tmp_path, fake_youtube, replay):
    fake_youtube(transcript=make_transcript(60, video_id=VIDEO), metadata=make_video(VIDEO))
    notes = [
        wire(make_notes(start).model_dump_json(), n=i)
        for i, start in enumerate(range(0, 3600, 600))
    ]
    covering = make_summary(starts=tuple(range(0, 3600, 600)))
    server = replay(ChunkNotes=notes, Summary=[wire(covering.model_dump_json(), n=99)])

    result = run(db, tmp_path, chunk_max_tokens=4000, map_concurrency=3)

    assert len(server.of("ChunkNotes")) == 6 and len(server.of("Summary")) == 1
    assert result.report["meta"]["input_tokens"] == 1000 * 7
    run_row = the_run(db)
    assert (run_row.path, run_row.chunks, run_row.calls) == ("map_reduce", 6, 7)
    assert float(run_row.cost_usd) == pytest.approx(sum(float(c.cost_usd) for c in llm_calls(db)))
    assert sorted(c.step for c in llm_calls(db)) == ["combine"] + ["map"] * 6


# --- Failures the SDK reports, retried by the flow --------------------------------------


@pytest.mark.parametrize(
    ("first", "status"),
    [
        (500, "api_error"),
        (429, "api_error"),
        (wire('{"tldr": "The video introduces the fir', status="incomplete"), "incomplete"),
        (wire('{"tldr": "complete JSON, but not a Summary"}'), "rejected"),
        (wire(refusal="I can't help with that."), "refused"),
    ],
    ids=["server-error", "rate-limit", "truncated", "invalid-json", "refusal"],
)
def test_bad_answer_is_logged_and_retried(db, tmp_path, fake_youtube, replay, first, status):
    fake_youtube(transcript=make_transcript(13, video_id=VIDEO), metadata=make_video(VIDEO))
    server = replay(Summary=[first, RECORDED])

    result = run(db, tmp_path)

    assert len(server.requests) == 2
    assert result.report["summary"]["key_points"]
    first_call, second_call = llm_calls(db)
    assert (first_call.status, second_call.status) == (status, "ok")
    assert (first_call.attempt, second_call.attempt) == (1, 2)
    assert first_call.error
    # Every answer keeps its tokens and cost, also an unusable one: it was billed too.
    # Without an answer (HTTP error) there are no tokens and the cost is 0, so the
    # total of the run stays known.
    answered = isinstance(first, dict)
    assert (first_call.input_tokens > 0) is answered
    assert (float(first_call.cost_usd) > 0) is answered
    run_row = the_run(db)
    total = float(first_call.cost_usd) + float(second_call.cost_usd)
    assert float(run_row.cost_usd) == pytest.approx(total)


def test_async_api_error_is_logged(db, tmp_path, fake_youtube, replay):
    fake_youtube(transcript=make_transcript(60, video_id=VIDEO), metadata=make_video(VIDEO))
    good = wire(make_notes(0).model_dump_json())
    covering = make_summary(starts=tuple(range(0, 3600, 600)))
    replay(ChunkNotes=[503, good], Summary=[wire(covering.model_dump_json())])

    run(db, tmp_path, chunk_max_tokens=4000, map_concurrency=1)

    statuses = [c.status for c in llm_calls(db) if c.step == "map"]
    assert statuses.count("api_error") == 1 and statuses.count("ok") == 6


# --- Plain text calls (python -m app.utils.call_llm) ------------------------------------


def test_plain_text_call(replay):
    server = replay(text=[wire("A transcript is the text of what is said in a video.")])
    assert call_llm("What is a transcript?", system="Be brief.").startswith("A transcript")
    [request] = server.requests
    assert (request["input"], request["instructions"]) == ("What is a transcript?", "Be brief.")
    assert "text" not in request or "format" not in request.get("text", {})


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (wire("   "), LLMError),
        (wire(status="incomplete"), LLMError),
        (500, openai.InternalServerError),
    ],
    ids=["empty", "incomplete", "server-error"],
)
def test_plain_text_call_failures(replay, answer, error):
    replay(text=[answer])
    with pytest.raises(error):
        call_llm("What is a transcript?")
