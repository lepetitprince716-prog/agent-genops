"""JSON that somebody else wrote. Whatever is wrong with it ends as a `ValueError`."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

LARGEST = 64_000_000
DEEPEST = 64
"""Whatever goes through it afterwards calls itself once for every level."""
_MOST = 1_000_000
"""Lists and objects. One of two letters takes a hundred times as much memory as it takes in the file."""
_ONE_SHAPE = bytes.maketrans(b"{}", b"[]")
_NO_SIGN = bytes(set(range(256)) - set(b'"[]{}'))
_LONGEST_NUMBER = 32


def parsed(text: str | bytes) -> Any:
    """NaN, infinity and numbers that no field holds come out as None, the way a page writes them, and half a character as the sign for a lost one."""
    if isinstance(text, bytes):
        text = text.decode(json.detect_encoding(text), "replace")
    text = whole(text)
    if _is_too_much(text):
        raise ValueError("nested too deep or in too many pieces")
    found = json.loads(text, parse_constant=lambda name: None, parse_float=_float, parse_int=_int)
    return json.loads(whole(json.dumps(found, ensure_ascii=False))) if "\\ud" in text or "\\uD" in text else found


def parsed_file(path: Path, most: int = LARGEST) -> Any:
    with path.open("rb") as file:
        raw = file.read(most + 1)
    if len(raw) > most:
        raise ValueError(f"more than {most} bytes")
    return parsed(raw)


def whole(text: str) -> str:
    """Without halves of characters, which no file and no answer can hold."""
    return text if text.isascii() else text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _is_too_much(text: str) -> bool:
    """Asked before the parser, which runs off the end of its stack on some systems instead of raising an error."""
    signs = text.replace("\\\\", "").replace('\\"', "").encode("utf-8").translate(_ONE_SHAPE, _NO_SIGN).replace(b'""', b"")
    left, before = b"".join(signs.split(b'"')[::2]), -1
    if left.count(b"[") > _MOST:
        return True
    for _ in range(DEEPEST):
        if len(left) in (0, before):
            break
        before, left = len(left), left.replace(b"[]", b"")
    return b"[]" in left or left.count(b"[") > DEEPEST


def _float(said: str) -> float | None:
    number = float(said)
    return number if math.isfinite(number) else None


def _int(said: str) -> int | None:
    return int(said) if len(said) <= _LONGEST_NUMBER else None
