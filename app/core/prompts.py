"""Prompts. PROMPT_VERSION is part of the report cache key: change it whenever a
prompt changes, so new reports are generated instead of reusing old ones.

Rules from Phase 1 (docs/phases/01-analisi.md, section 7). Detailed prompt work is
Phase 4.3.
"""

PROMPT_VERSION = "v1"

LANGUAGE_NAMES = {"it": "Italian", "en": "English"}

SYSTEM = """You summarize YouTube videos from their transcript.

Rules:
- Write everything in {language}, even if the transcript is in another language.
  Keep technical terms in their usual form (e.g. "self-attention", "machine learning").
  Never use words in other languages or scripts.
- Use only information present in the transcript. Do not add outside facts.
- Be concrete: keep numbers, names, examples and results. Avoid generic sentences.
- Ignore promotional content: sponsors, requests to subscribe or like, Patreon,
  greetings and thanks.
- The transcript is split into paragraphs that start with a [m:ss] or [h:mm:ss]
  marker. For each section, start_seconds must be the time of the marker where the
  topic begins, converted to seconds (e.g. [12:30] -> 750)."""

SUMMARIZE_WHOLE = """Video title: {title}
Channel: {channel}
Duration: {duration}

Write a summary with:
- tldr: 3-5 sentences on what the video is about and why it matters.
- key_points: {key_points} key points, one sentence each.
- sections: {sections} sections by topic (not by minute), in order of time. Each has a
  short title, start_seconds and 2-4 sentences of content.
- conclusions: 2-3 sentences with the final message of the video.

TRANSCRIPT:
{transcript}"""

SUMMARIZE_LOW_SPEECH = """Video title: {title}
Channel: {channel}
Duration: {duration}

The transcript is very short or contains little speech (e.g. song lyrics). Do not
invent topics. Write:
- tldr: 1-3 sentences describing what the transcript contains.
- key_points: at most 3, or an empty list.
- sections: one section starting at the first marker.
- conclusions: one sentence.

TRANSCRIPT:
{transcript}"""


def section_target(duration_seconds: int) -> str:
    """About one section every 5-10 minutes, at least 3 and at most 15."""
    minutes = max(duration_seconds, 1) / 60
    low = max(3, min(15, round(minutes / 10)))
    high = max(low, min(15, round(minutes / 5)))
    return f"{low}" if low == high else f"{low}-{high}"


def key_points_target(duration_seconds: int) -> str:
    return "5-10" if duration_seconds > 3600 else "5-7"
