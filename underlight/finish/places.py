"""The places to draw anew: what the desk keeps of each, and the area it covers."""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal, get_args

import numpy as np

Part = Literal["face", "hand", "eye"]
PARTS: tuple[Part, ...] = get_args(Part)
MOST = 12
WIDER = {"face": 1.12, "hand": 1.3, "eye": 1.3}
"""A hand is seldom whole inside its box, and a face ends at the chin."""


@dataclass(frozen=True)
class Found:
    """One place, as shares of the picture."""

    part: Part
    left: float
    top: float
    right: float
    bottom: float
    sure: float = 1.0

    @property
    def box(self) -> tuple[float, float, float, float]:
        return self.left, self.top, self.right, self.bottom


@dataclass(frozen=True)
class Place:
    """One face, hand or eye: its box as shares of the picture, and what an AI saw there, in words for the model."""

    part: Part
    box: tuple[float, float, float, float]
    words: str = ""

    def told(self) -> dict[str, Any]:
        return {"part": self.part, "box": [round(side, 4) for side in self.box], **({"words": self.words} if self.words else {})}


def of(found: Iterable[Found]) -> list[Place]:
    return [Place(one.part, one.box) for one in found]


def read(given: Any) -> list[Place]:
    """Places as somebody wrote them. Raises ValueError with what is wrong."""
    if isinstance(given, str):
        given = json.loads(given)
    if not isinstance(given, list):
        raise ValueError("places are a list")
    return [_read(one) for one in given[:MOST]]


def _read(one: Any) -> Place:
    if not isinstance(one, dict) or one.get("part") not in PARTS:
        raise ValueError(f"part is one of {', '.join(PARTS)}")
    box = one.get("box")
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(isinstance(side, (int, float)) and 0 <= side <= 1 for side in box) or box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError("box is left, top, right, bottom, shares of the picture from 0 to 1")
    return Place(one["part"], tuple(float(side) for side in box), str(one.get("words") or "").strip())


def written(places: Iterable[Place]) -> str:
    return json.dumps([place.told() for place in places], ensure_ascii=False)


def areas(places: list[Place], width: int, height: int) -> list[np.ndarray]:
    """What may change for each place. No pixel belongs to two of them: a hand before a face keeps what it covers."""
    drawn = [_rounded(place, width, height) for place in places]
    taken = np.zeros((height, width), bool)
    result: dict[int, np.ndarray] = {}
    for number in sorted(range(len(places)), key=lambda number: (PARTS.index(places[number].part) != 1, number)):
        result[number] = drawn[number] & ~taken
        taken |= drawn[number]
    return [result[number] for number in range(len(places))]


def _rounded(place: Place, width: int, height: int) -> np.ndarray:
    """The box, a little wider, with round corners: closer to a head or a hand than its edges are."""
    left, top, right, bottom = place.box
    wider = WIDER[place.part]
    across, down = max((right - left) * width * wider / 2, 4), max((bottom - top) * height * wider / 2, 4)
    x = (np.arange(width) + 0.5 - (left + right) / 2 * width) / across
    y = (np.arange(height) + 0.5 - (top + bottom) / 2 * height) / down
    return np.abs(x)[None] ** 3 + np.abs(y)[:, None] ** 3 <= 1
