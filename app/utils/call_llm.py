"""Single entry point for LLM calls.

Nodes only ever call `call_llm(prompt)`: model and effort come from environment
variables (see .env.example), so the provider settings can change without touching
any node.
"""

import os

import anthropic
from dotenv import load_dotenv

load_dotenv()

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"  # low | medium | high | xhigh | max
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(RuntimeError):
    """The model answered, but not with usable text (refusal or truncated output)."""


_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    # Credentials: ANTHROPIC_API_KEY (or an `ant auth login` profile).
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def call_llm(prompt: str, *, system: str | None = None, max_tokens: int = 16000) -> str:
    """Send one user prompt and return the model's text answer."""
    kwargs = {}
    if system:
        kwargs["system"] = system

    response = _get_client().beta.messages.create(
        model=os.getenv("LLM_MODEL", DEFAULT_MODEL),
        max_tokens=max_tokens,
        output_config={"effort": os.getenv("LLM_EFFORT", DEFAULT_EFFORT)},
        # If a safety classifier declines, the API retries on a fallback model.
        betas=[FALLBACK_BETA],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
        **kwargs,
    )

    if response.stop_reason == "refusal":
        raise LLMError(f"Request refused: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise LLMError(f"Output truncated at max_tokens={max_tokens}")

    return "".join(block.text for block in response.content if block.type == "text")


if __name__ == "__main__":
    answer = call_llm("In one sentence: what is a YouTube transcript?")
    print(f"Model: {os.getenv('LLM_MODEL', DEFAULT_MODEL)}")
    print(f"Answer: {answer}")
