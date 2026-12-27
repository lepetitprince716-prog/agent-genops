from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from functools import lru_cache

_WORDS = re.compile(r"[a-z0-9]+|[\u3041-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]+")
_KATAKANA = {code: code - 0x60 for code in range(0x30A1, 0x30F7)}


def plain(text: str) -> str:
    """Wide and narrow letters, capitals and the two kinds of kana count as the same."""
    return unicodedata.normalize("NFKC", text).casefold().translate(_KATAKANA)


@lru_cache(maxsize=256)
def words(text: str) -> tuple[str, ...]:
    """Latin words, and runs of Chinese, Japanese or Korean, which have no spaces to split at."""
    return tuple(_WORDS.findall(plain(text)))


def score(wanted: Sequence[str], fields: Sequence[tuple[int, str]]) -> float:
    """How well plain texts, each with its weight, answer all wanted words. 0 when one of them is nowhere."""
    total = 0.0
    for word in wanted:
        best = max((weight * hit for weight, text in fields if (hit := _hit(word, text))), default=0)
        if not best:
            return 0
        total += best
    return total


def _hit(word: str, text: str) -> float:
    at = text.find(word)
    if at >= 0:
        return 1 if at == 0 or not text[at - 1].isalnum() or not word.isascii() else 0.6
    if word.isascii() or len(word) < 3:
        return 0
    pairs = {word[i : i + 2] for i in range(len(word) - 1)}
    for run in _WORDS.findall(text):
        if not run.isascii() and len(run) > 1:
            there = {run[i : i + 2] for i in range(len(run) - 1)}
            shared = len(pairs & there)
            if shared and shared / min(len(pairs), len(there)) >= 0.5:
                return 0.4
    return 0
