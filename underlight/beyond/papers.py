"""How much larger the paper gets: sides in pixels or in parts of the picture, or a shape people need."""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SIDES = ("left", "top", "right", "bottom")
SHAPES = {"square": (1, 1), "print": (3, 2), "classic": (4, 3), "post": (4, 5), "screen": (16, 9), "story": (9, 16), "phone": (9, 19.5), "cinema": (2.39, 1)}
"""Wide over high. `print` and `classic` lie or stand as the picture does."""
EITHER_WAY = ("print", "classic")
_PARTS = 8
"""A number up to this is a part of the picture, a larger one is pixels. Four whole numbers, as `told` gives them, are always pixels."""


@dataclass(frozen=True)
class Paper:
    """New paper around a picture, in its own pixels."""

    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0

    def told(self) -> dict[str, int]:
        return {side: getattr(self, side) for side in SIDES}

    @property
    def is_any(self) -> bool:
        return any(self.told().values())

    def size(self, width: int, height: int) -> tuple[int, int]:
        return self.left + width + self.right, self.top + height + self.bottom


def read(given: Any, width: int, height: int) -> Paper:
    """`{"top": 0.5}` is half the picture more above it, `{"right": 400}` pixels, `{"all": 0.3}` a step back on every side.
    `{"shape": "phone", "at": [0.5, 1]}` is a shape or a size, and `at` says where the picture lies in it: 0 left or top, 1 right or bottom. Both together: the sides first, then the shape."""
    if isinstance(given, str):
        given = {"shape": given}
    if not isinstance(given, Mapping) or (strange := {*given} - {*SIDES, "all", "shape", "at", "of"}):
        raise ValueError(", ".join(sorted(map(str, strange))) if isinstance(given, Mapping) else str(given)[:80])
    parts = 0 if all(isinstance(given.get(side), int) for side in SIDES) else _PARTS
    sides = [_pixels(given.get(side, given.get("all", 0)), whole, parts) for side, whole in zip(SIDES, (width, height) * 2)]
    paper = Paper(*sides)
    return _shaped(paper, width, height, given["shape"], given.get("at") or (0.5, 0.5)) if given.get("shape") else paper


def _pixels(value: Any, whole: int, parts: int) -> int:
    if isinstance(value, str) and (share := re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", value)):
        value = float(share[1]) / 100
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 10**6:
        raise ValueError(str(value)[:40])
    return round(value * whole if value <= parts else value)


def _shaped(paper: Paper, width: int, height: int, shape: Any, at: Any) -> Paper:
    ratio = _ratio(str(shape).strip().lower(), width, height)
    if not isinstance(at, (list, tuple)) or len(at) != 2 or not all(isinstance(value, (int, float)) and 0 <= value <= 1 for value in at):
        raise ValueError(str(at)[:40])
    wide, high = paper.size(width, height)
    more_wide, more_high = max(round(high * ratio) - wide, 0), max(round(wide / ratio) - high, 0)
    left, top = round(more_wide * at[0]), round(more_high * at[1])
    return Paper(paper.left + left, paper.top + top, paper.right + more_wide - left, paper.bottom + more_high - top)


def _ratio(shape: str, width: int, height: int) -> float:
    if shape in SHAPES:
        wide, high = SHAPES[shape]
        return high / wide if shape in EITHER_WAY and height > width else wide / high
    pair = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[:x×/*]\s*(\d+(?:\.\d+)?)", shape)
    if not pair or not float(pair[1]) or not float(pair[2]) or not 1 / 8 <= float(pair[1]) / float(pair[2]) <= 8:
        raise ValueError(shape[:40])
    return float(pair[1]) / float(pair[2])


def shape_of(width: int, height: int) -> str:
    """The shape this is, or nothing."""
    for name, (wide, high) in SHAPES.items():
        for ratio in (wide / high, *((high / wide,) if name in EITHER_WAY else ())):
            if abs(width - height * ratio) <= 1.5 or abs(height - width / ratio) <= 1.5:
                return name
    return ""
