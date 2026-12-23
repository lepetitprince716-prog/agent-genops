"""One way of drawing for the whole picture, named at its very beginning."""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

_WAYS: dict[str, str] = json.loads(Path(__file__).with_name("ways.json").read_text(encoding="utf-8"))
USUAL = "A hand-painted illustration in soft colours"
"""Both models keep people and room in one hand with it. Gouache tears the edges of the paper, ink hatches the shadows black."""
_A_THING = re.compile(r"\b(hold(s|ing)?|hang(s|ing)?|read(s|ing)?|on the wall)\b|[挂掛拿抱读讀翻読持飾]|看着|看著|들고|걸려|읽", re.IGNORECASE)
"""Beside these words a painting or a comic is something in the picture."""


def of(idea: str, before: Iterable[str] = (), dressed: bool = False) -> str:
    """The person's own way, else that of the sheet before, else the usual one. `dressed`: a style decides it, unless somebody named one."""
    named = next((way for said in (idea, *before) if (way := _named(said))), "")
    return named or ("" if dressed else USUAL)


def _named(said: str) -> str:
    if known := next((way for way in (USUAL, *_WAYS) if way in said), ""):
        return known
    parts = [part for part in re.split(r"[,.;:!?\n，。；：！？、]", said) if not _A_THING.search(part)]
    return next((way for way, words in _WAYS.items() if any(re.search(words, part, re.IGNORECASE) for part in parts)), "")
