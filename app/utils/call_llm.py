"""Single entry point for LLM calls (OpenAI, Responses API).

Nodes only ever call `call_llm(prompt)`: the model and reasoning effort come from
environment variables (see .env.example), so they can change without touching
any node.
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

DEFAULT_MODEL = "gpt-5.4-mini"


class LLMError(RuntimeError):
    """The model answered, but not with usable text (truncated or empty output)."""


_client: OpenAI | None = None


def _get_client() -> OpenAI:
    # Reads OPENAI_API_KEY from the environment (.env).
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


def call_llm(prompt: str, *, system: str | None = None, max_output_tokens: int = 16000) -> str:
    """Send one user prompt and return the model's text answer."""
    kwargs = {}
    if system:
        kwargs["instructions"] = system
    effort = os.getenv("LLM_REASONING_EFFORT")  # only for reasoning models (gpt-5.x)
    if effort:
        kwargs["reasoning"] = {"effort": effort}

    response = _get_client().responses.create(
        model=os.getenv("LLM_MODEL", DEFAULT_MODEL),
        input=prompt,
        max_output_tokens=max_output_tokens,
        **kwargs,
    )

    # Raising (instead of returning partial text) lets PocketFlow's max_retries kick in.
    if response.status == "incomplete":
        raise LLMError(f"Incomplete response: {response.incomplete_details}")
    text = response.output_text
    if not text.strip():
        raise LLMError("Empty response")
    return text


if __name__ == "__main__":
    answer = call_llm("In one sentence: what is a YouTube transcript?")
    print(f"Model: {os.getenv('LLM_MODEL', DEFAULT_MODEL)}")
    print(f"Answer: {answer}")
