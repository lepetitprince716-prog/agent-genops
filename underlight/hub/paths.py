"""Paths inside what an operation is given, before anything opens them."""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

_WORDS = {"idea", "prompt", "added", "words", "question", "answer", "text"}
"""Arguments that hold a person's or an AI's sentences."""
_ELSEWHERE = re.compile(r"[\s\"']*(?:file:)?[\\/](?:[\\/]|\?\?[\\/])", re.I)
_WHOLE = re.compile(r"[\s\"']*(?:[A-Za-z]:|[\\/~]|file:)|(?:.*[\\/])?\.\.(?:[\\/]|$)", re.I | re.S)


def elsewhere(given: Any) -> str:
    """The first path to another computer or to a device. Windows signs in at the other computer as soon as somebody only looks whether such a file is there."""
    return next((text for text in _strings(given) if _ELSEWHERE.match(text)), "")


def whole(given: Any) -> str:
    """The first path that names a place of its own on this computer."""
    return next((text for text in _strings(given) if _WHOLE.match(text)), "")


def _strings(given: Any) -> Iterator[str]:
    if isinstance(given, str):
        yield given
    elif isinstance(given, dict):
        for name, value in given.items():
            if name not in _WORDS:
                yield from _strings(value)
    elif isinstance(given, list):
        for value in given:
            yield from _strings(value)
