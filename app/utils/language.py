"""Output language check (requirement RNF-12).

Italian and English summaries must be written in the Latin script. In Phase 1 a
Russian word ("обратно") appeared in an Italian summary: such words are detected
here so the node can retry.
"""

import re

# Cyrillic, Greek, Armenian, Hebrew, Arabic, Devanagari, Thai, Hangul, CJK, kana.
FOREIGN_SCRIPT_RE = re.compile(
    r"[Ͱ-ϿЀ-ԯ԰-֏֐-׿؀-ۿ"
    r"ऀ-ॿ฀-๿ᄀ-ᇿ぀-ヿ㐀-䶿"
    r"一-鿿가-힯]"
)


def foreign_script_words(text: str) -> list[str]:
    """Words of `text` that contain characters of a non-Latin script."""
    return [w for w in text.split() if FOREIGN_SCRIPT_RE.search(w)]


def has_foreign_script(text: str) -> bool:
    return bool(FOREIGN_SCRIPT_RE.search(text))
