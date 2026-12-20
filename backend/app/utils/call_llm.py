"""Single entry point for LLM calls (OpenAI, Responses API).

Nodes only call `call_llm` / `call_llm_structured`: the model and reasoning effort
come from environment variables (see .env.example), so they can change without
touching any node.

Every request is written to the analysis log (app/services/llm_log.py), whatever
its outcome: `ok`, `incomplete`, `refused`, `rejected` or `api_error` (`rejected` is
also set later by the node whose validation refuses the answer). `step` and
`chunk_index` say which part of the flow made the call.

Every answer is logged with its tokens and cost, also when it cannot be used: the
SDK parses the structured output before we see the response, so a truncated or
invalid JSON answer is read again from the raw HTTP body (`with_raw_response`).
"""

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn

from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAI
from pydantic import BaseModel, ValidationError

from app.core.schemas import Usage
from app.db.models import utcnow
from app.services import llm_log

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEFAULT_MODEL = "gpt-5.4-mini"

# USD per 1M tokens (input, cached input, output), standard tier, from the model pages
# of developers.openai.com (checked December 2026). Unknown models get cost_usd=None
# instead of a wrong number.
PRICES_PER_MTOK: dict[str, tuple[float, float, float]] = {
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
    "gpt-5.4-nano": (0.20, 0.02, 1.25),
    "gpt-5.4": (2.50, 0.25, 15.00),
    "gpt-5.5": (5.00, 0.50, 30.00),
}


class LLMError(RuntimeError):
    """The model answered, but not with usable output (truncated, empty or refused)."""


_client: OpenAI | None = None


def _get_client() -> OpenAI:
    # Reads OPENAI_API_KEY from the environment (.env).
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


def _model() -> str:
    return os.getenv("LLM_MODEL", DEFAULT_MODEL)


def _effort() -> str | None:
    return os.getenv("LLM_REASONING_EFFORT") or None  # only for reasoning models (gpt-5.x)


def _common_kwargs(system: str | None) -> dict:
    kwargs = {}
    if system:
        kwargs["instructions"] = system
    effort = _effort()
    if effort:
        kwargs["reasoning"] = {"effort": effort}
    return kwargs


def _token_details(response) -> tuple[int, int, int, int]:
    """(input, cached input, output, reasoning) tokens; zeros when the API gave none."""
    u = getattr(response, "usage", None)
    if u is None:
        return 0, 0, 0, 0
    cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
    reasoning = getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0) or 0
    return u.input_tokens or 0, cached, u.output_tokens or 0, reasoning


def cost_usd(model: str, input_tokens: int, cached_tokens: int, output_tokens: int):
    """Cached input tokens are part of the input tokens, billed at their own price.
    Reasoning tokens are part of the output tokens: not billed twice."""
    prices = PRICES_PER_MTOK.get(model)
    if prices is None:
        return None
    price_in, price_cached, price_out = prices
    total = (
        (input_tokens - cached_tokens) * price_in
        + cached_tokens * price_cached
        + output_tokens * price_out
    )
    return round(total / 1e6, 6)


def _usage(response, model: str) -> Usage:
    input_tokens, cached, output_tokens, _ = _token_details(response)
    return Usage(
        calls=1,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd(model, input_tokens, cached, output_tokens),
    )


def _response_text(response) -> str | None:
    """The raw answer: output text (JSON for structured calls), or the refusal."""
    text = getattr(response, "output_text", None)
    if text:
        return text
    refusals = [
        part.refusal
        for item in getattr(response, "output", None) or []
        for part in getattr(item, "content", None) or []
        if getattr(part, "type", None) == "refusal"
    ]
    return "\n".join(refusals) if refusals else text


class _CallLog:
    """Measures one request and writes it to the log when it ends."""

    def __init__(self, *, step, chunk_index, model, system, prompt, max_output_tokens, schema):
        self.step = step
        self.chunk_index = chunk_index
        self.model = model
        self.system = system
        self.prompt = prompt
        self.max_output_tokens = max_output_tokens
        self.schema = schema.__name__ if schema is not None else None
        self.started_at = utcnow()
        self.t0 = time.perf_counter()

    def write(self, status: str, response=None, error: str | None = None):
        input_tokens, cached, output_tokens, reasoning = _token_details(response)
        return llm_log.record_call(
            step=self.step,
            chunk_index=self.chunk_index,
            model=self.model,
            response_model=getattr(response, "model", None),
            reasoning_effort=_effort(),
            max_output_tokens=self.max_output_tokens,
            output_schema=self.schema,
            status=status,
            error=error,
            response_id=getattr(response, "id", None),
            input_tokens=input_tokens,
            cached_input_tokens=cached,
            output_tokens=output_tokens,
            reasoning_tokens=reasoning,
            # No answer (API error): no tokens, nothing billed; 0 (None for an unknown
            # model), not "unknown", so the total of the run stays known.
            cost_usd=cost_usd(self.model, input_tokens, cached, output_tokens),
            started_at=self.started_at,
            finished_at=utcnow(),
            duration_ms=round((time.perf_counter() - self.t0) * 1000),
            system_prompt=self.system,
            user_prompt=self.prompt,
            response_text=_response_text(response) if response is not None else None,
        )


def _from_body(body: dict):
    """The raw JSON of an answer, read like an SDK response by the helpers above."""
    response = json.loads(json.dumps(body), object_hook=lambda d: SimpleNamespace(**d))
    response.output_text = "".join(
        part.text
        for item in getattr(response, "output", None) or []
        for part in getattr(item, "content", None) or []
        if getattr(part, "type", None) == "output_text"
    )
    return response


def _unparsable(body: dict, call: "_CallLog", error: ValidationError) -> NoReturn:
    """The SDK could not parse the structured output: log the answer with its tokens
    and cost (truncated: `incomplete`; complete but invalid: `rejected`) and raise."""
    response = _from_body(body)
    _incomplete(response, call)
    detail = f"Invalid structured output: {error.errors()[0].get('msg', error)}"
    call.write("rejected", response, detail)
    raise LLMError(detail)


def _incomplete(response, call: _CallLog) -> None:
    if response.status == "incomplete":
        detail = f"Incomplete response: {response.incomplete_details}"
        call.write("incomplete", response, detail)
        raise LLMError(detail)


def call_llm(
    prompt: str,
    *,
    system: str | None = None,
    max_output_tokens: int = 16000,
    step: str = "manual",
    chunk_index: int | None = None,
) -> str:
    """Send one user prompt and return the model's text answer."""
    model = _model()
    call = _CallLog(
        step=step,
        chunk_index=chunk_index,
        model=model,
        system=system,
        prompt=prompt,
        max_output_tokens=max_output_tokens,
        schema=None,
    )
    try:
        response = _get_client().responses.create(
            model=model,
            input=prompt,
            max_output_tokens=max_output_tokens,
            **_common_kwargs(system),
        )
    except Exception as exc:
        call.write("api_error", error=repr(exc))
        raise
    # Raising (instead of returning partial text) lets PocketFlow's max_retries kick in.
    _incomplete(response, call)
    text = response.output_text
    if not text.strip():
        call.write("refused", response, "Empty response")
        raise LLMError("Empty response")
    call.write("ok", response)
    return text


def call_llm_structured[T: BaseModel](
    prompt: str,
    schema: type[T],
    *,
    system: str | None = None,
    max_output_tokens: int = 16000,
    step: str = "manual",
    chunk_index: int | None = None,
) -> tuple[T, Usage]:
    """Send one prompt and return the answer parsed into `schema`, plus token usage.

    `usage.call_id` is the id of the call in the log, for `llm_log.mark_rejected`.
    """
    model = _model()
    call = _CallLog(
        step=step,
        chunk_index=chunk_index,
        model=model,
        system=system,
        prompt=prompt,
        max_output_tokens=max_output_tokens,
        schema=schema,
    )
    try:
        raw = _get_client().responses.with_raw_response.parse(
            model=model,
            input=prompt,
            text_format=schema,
            max_output_tokens=max_output_tokens,
            **_common_kwargs(system),
        )
    except Exception as exc:
        call.write("api_error", error=repr(exc))
        raise
    try:
        response = raw.parse()
    except ValidationError as exc:
        _unparsable(raw.http_response.json(), call, exc)
    return _parsed(response, model, call)


async def acall_llm_structured[T: BaseModel](
    prompt: str,
    schema: type[T],
    *,
    system: str | None = None,
    max_output_tokens: int = 16000,
    step: str = "manual",
    chunk_index: int | None = None,
) -> tuple[T, Usage]:
    """Async version, for the parallel Map step (AsyncParallelBatchNode).

    A client per call: the CLI runs each analysis in a new event loop (asyncio.run),
    and an async client must not outlive the loop it was created in.
    """
    model = _model()
    call = _CallLog(
        step=step,
        chunk_index=chunk_index,
        model=model,
        system=system,
        prompt=prompt,
        max_output_tokens=max_output_tokens,
        schema=schema,
    )
    async with AsyncOpenAI() as client:
        try:
            raw = await client.responses.with_raw_response.parse(
                model=model,
                input=prompt,
                text_format=schema,
                max_output_tokens=max_output_tokens,
                **_common_kwargs(system),
            )
        except Exception as exc:
            call.write("api_error", error=repr(exc))
            raise
        try:
            response = raw.parse()  # `with_raw_response` objects parse synchronously
        except ValidationError as exc:
            _unparsable(raw.http_response.json(), call, exc)
    return _parsed(response, model, call)


def _parsed(response, model: str, call: _CallLog):
    _incomplete(response, call)
    parsed = response.output_parsed
    if parsed is None:  # refusal or empty output
        call.write("refused", response, "No structured output in the response")
        raise LLMError("No structured output in the response")
    usage = _usage(response, model)
    usage.call_id = call.write("ok", response)
    return parsed, usage


if __name__ == "__main__":
    from app.config import Settings
    from app.services.backend import open_backend

    # Logged as a call outside any run (step "manual"), if the log is on.
    with llm_log.standalone_log(open_backend(Settings.from_env()).llm_log):
        answer = call_llm("In one sentence: what is a YouTube transcript?")
    print(f"Model: {_model()}")
    print(f"Answer: {answer}")
