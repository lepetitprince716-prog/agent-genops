from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from typing import Any

from ..hub import Call, Trouble

LIMITS = {"x": (-0.3, 1.3), "y": (-0.3, 1.3), "front": (-1.0, 1.0), "strength": (0.0, 1.0), "warm": (-1.0, 1.0), "hard": (0.0, 1.0)}
SECOND = "second_"


@dataclass(frozen=True)
class Lamp:
    """`x` and `y` are shares of the picture from its upper left corner and may lie a little outside. `front` goes from 1, before
    the picture, over 0, beside what is drawn, to -1, behind it. `warm` goes from -1, cold, to 1. `hard` 0 is a soft lamp."""

    x: float = 0.12
    y: float = 0.15
    front: float = 0.4
    strength: float = 0.7
    warm: float = 0.5
    hard: float = 0.2

    @property
    def out(self) -> float:
        """How far it stands before the picture, in widths of the longer side. Below zero it is behind."""
        return self.front * (0.8 if self.front > 0 else 0.6)


NAMES = tuple(field.name for field in fields(Lamp))
NEXT = Lamp(x=0.9, y=0.2, front=-0.5, strength=0.7, warm=-0.4, hard=0.3)
"""Where a second one begins."""
OFF = Lamp(x=0.95, y=0.2, front=-0.5, strength=0.0, warm=-0.3, hard=0.3)


def read(given: Any) -> tuple[Lamp, ...]:
    """One or two lamps as an AI, the page or a sheet writes them."""
    if isinstance(given, dict):
        given = [given]
    if not isinstance(given, list) or not 1 <= len(given) <= 2:
        raise Trouble("wrong_lamps", given=str(given)[:120])
    return _lit(*(_one(lamp) for lamp in given))


def _lit(first: Lamp, second: Lamp = OFF) -> tuple[Lamp, ...]:
    """A second one without strength is none, whoever says so."""
    return (first, second) if second.strength > 0 else (first,)


def _one(given: Any) -> Lamp:
    if not isinstance(given, dict) or any(name not in LIMITS or isinstance(value, bool) or not isinstance(value, (int, float)) or value != value for name, value in given.items()):
        raise Trouble("wrong_lamps", given=str(given)[:120])
    return Lamp(**{name: min(max(float(value), LIMITS[name][0]), LIMITS[name][1]) for name, value in given.items()})


def told(lamps: Iterable[Lamp]) -> list[dict[str, float]]:
    return [{name: round(value, 3) for name, value in asdict(lamp).items()} for lamp in lamps]


def to_node(lamps: tuple[Lamp, ...]) -> dict[str, float]:
    first, second = told((*lamps, OFF)[:2])
    return {**first, **{SECOND + name: value for name, value in second.items()}}


def from_node(values: dict[str, Any]) -> tuple[Lamp, ...]:
    return _lit(*(Lamp(**{name: float(values[before + name]) for name in NAMES}) for before in ("", SECOND)))


def in_words(call: Call, lamps: tuple[Lamp, ...]) -> str:
    """Where the light comes from, in the words of the card."""
    lit = [lamp for lamp in lamps if lamp.strength > 0] or lamps[:1]
    return call.say("light.and").join(call.say("light.comma").join(call.say(f"light.{word}") for word in _words(lamp)) for lamp in lit)


def _words(lamp: Lamp) -> list[str]:
    across, down = lamp.x - 0.5, lamp.y - 0.5
    side = ("left" if across < 0 else "right") if abs(across) > 0.18 else ""
    height = ("above" if down < 0 else "below") if abs(down) > 0.28 else ""
    where = side or height or "ahead"
    if lamp.front < -0.15:
        where = f"behind_{side}" if side else "behind"
    return [
        f"from.{where}", *([f"height.{height}"] if side and height else []),
        *(["warm"] if lamp.warm > 0.15 else ["cold"] if lamp.warm < -0.15 else []), *(["hard"] if lamp.hard > 0.6 else ["soft"] if lamp.hard < 0.4 else []),
    ]
