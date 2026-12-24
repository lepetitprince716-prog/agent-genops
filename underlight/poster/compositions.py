from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from ..hub import Trouble
from .faces import OF_THIS_COMPUTER, SCRIPTS, voices

LOOKS = ("open", "wall", "tower", "apart", "sheet", "behind", "gallery", "spine")
_INK = re.compile(r"#[0-9a-fA-F]{6}")
_WAYS, _ROLES = ("across", "down", "up"), ("title", "line", "when", "where", "by")


def read(given: Any) -> list[dict[str, Any]]:
    """Compositions from outside, down to what the drawing needs. Nothing else gets through."""
    try:
        if not isinstance(given, list) or len(given) > 6:
            raise ValueError("a list of up to six posters is needed")
        return [_one(composition) for composition in given]
    except (KeyError, TypeError, ValueError) as error:
        raise Trouble("poster_unclear", detail=str(error)) from None


def _one(given: Mapping[str, Any]) -> dict[str, Any]:
    canvas = [_number(side, 50, 20_000) for side in given["canvas"]]
    if len(canvas) != 2:
        raise ValueError("canvas is a width and a height")
    paper = str(given.get("paper", ""))
    return {
        "look": _of(given["look"], LOOKS), "voice": _of(given["voice"], (*voices(), *OF_THIS_COMPUTER)), "script": _of(given["script"], SCRIPTS), "canvas": canvas,
        "at": [_number(side, 0, 20_000) for side in given["at"]][:2], "tall": _number(given["tall"], 50, 20_000), "paper": _ink(paper) if paper else "",
        "blocks": [_block(block) for block in given["blocks"][:12]],
    }


def _block(given: Mapping[str, Any]) -> dict[str, Any]:
    known = {
        "role": _of(given["role"], _ROLES), "words": str(given["words"])[:600], "voice": _of(given["voice"], (*voices(), *OF_THIS_COMPUTER)), "way": _of(given["way"], _WAYS),
        "align": _of(given["align"], ("left", "right")), "loud": bool(given.get("loud")), "ink": _ink(given["ink"]),
        "rows": [{"text": str(row["text"])[:300], **{name: _number(row[name], low, 20_000) for name, low in (("size", 1), ("x", -20_000), ("y", -20_000))}} for row in given["rows"][:40]],
    }
    return {**known, **({"behind": True} if given.get("behind") else {}), **({"apart": str(given["apart"])[:8]} if given.get("apart") else {})}


def _number(value: Any, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"{value} is no length")
    return round(float(value), 2)


def _of(value: Any, known: Any) -> str:
    if value not in known:
        raise ValueError(f"{value} is none of {', '.join(known)}")
    return value


def _ink(value: Any) -> str:
    if not isinstance(value, str) or not _INK.fullmatch(value):
        raise ValueError(f"{value} is no colour like #1a2b3c")
    return value.lower()
