"""Single entry point for LLM calls (OpenAI, Responses API).

Nodes only call `call_llm` / `call_llm_structured`: the model and reasoning effort
come from environment variables (see .env.example), so they can change without
touching any node.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAI
from pydantic import BaseModel

from app.core.schemas import Usage

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEFAULT_MODEL = "gpt-5.4-mini"

# USD per 1M tokens (input, output), standard tier, developers.openai.com/api/docs/pricing
# (December 2026). Unknown models get cost_usd=None instead of a wrong number.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-5.4-mini": (0.75, 4.50),
    "gpt-5.4-nano": (0.20, 1.25),
    "gpt-5.4": (2.50, 15.00),
    "gpt-5.5": (5.00, 30.00),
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


def _common_kwargs(system: str | None) -> dict:
    kwargs = {}
    if system:
        kwargs["instructions"] = system
    effort = os.getenv("LLM_REASONING_EFFORT")  # only for reasoning models (gpt-5.x)
    if effort:
        kwargs["reasoning"] = {"effort": effort}
    return kwargs


def _usage(response, model: str) -> Usage:
    u = response.usage
    prices = PRICES_PER_MTOK.get(model)
    cost = None
    if prices and u is not None:
        cost = round((u.input_tokens * prices[0] + u.output_tokens * prices[1]) / 1e6, 6)
    return Usage(
        calls=1,
        input_tokens=u.input_tokens if u else 0,
        output_tokens=u.output_tokens if u else 0,
        cost_usd=cost,
    )


def call_llm(prompt: str, *, system: str | None = None, max_output_tokens: int = 16000) -> str:
    """Send one user prompt and return the model's text answer."""
    response = _get_client().responses.create(
        model=_model(),
        input=prompt,
        max_output_tokens=max_output_tokens,
        **_common_kwargs(system),
    )
    # Raising (instead of returning partial text) lets PocketFlow's max_retries kick in.
    if response.status == "incomplete":
        raise LLMError(f"Incomplete response: {response.incomplete_details}")
    text = response.output_text
    if not text.strip():
        raise LLMError("Empty response")
    return text


def call_llm_structured[T: BaseModel](
    prompt: str,
    schema: type[T],
    *,
    system: str | None = None,
    max_output_tokens: int = 16000,
) -> tuple[T, Usage]:
    """Send one prompt and return the answer parsed into `schema`, plus token usage."""
    model = _model()
    response = _get_client().responses.parse(
        model=model,
        input=prompt,
        text_format=schema,
        max_output_tokens=max_output_tokens,
        **_common_kwargs(system),
    )
    return _parsed(response, model)


async def acall_llm_structured[T: BaseModel](
    prompt: str,
    schema: type[T],
    *,
    system: str | None = None,
    max_output_tokens: int = 16000,
) -> tuple[T, Usage]:
    """Async version, for the parallel Map step (AsyncParallelBatchNode).

    A client per call: the CLI runs each analysis in a new event loop (asyncio.run),
    and an async client must not outlive the loop it was created in.
    """
    model = _model()
    async with AsyncOpenAI() as client:
        response = await client.responses.parse(
            model=model,
            input=prompt,
            text_format=schema,
            max_output_tokens=max_output_tokens,
            **_common_kwargs(system),
        )
    return _parsed(response, model)


def _parsed(response, model: str):
    if response.status == "incomplete":
        raise LLMError(f"Incomplete response: {response.incomplete_details}")
    parsed = response.output_parsed
    if parsed is None:  # refusal or empty output
        raise LLMError("No structured output in the response")
    return parsed, _usage(response, model)


if __name__ == "__main__":
    answer = call_llm("In one sentence: what is a YouTube transcript?")
    print(f"Model: {_model()}")
    print(f"Answer: {answer}")
