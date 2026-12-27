"""The real parameters of a picture model that a person may turn, under the names the world knows them by."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import sqrt
from typing import Any

from ..hub import Trouble, near

SIZE = ("width", "height")


@dataclass(frozen=True)
class Dial:
    """`low` and `high` are what this model was seen to draw well with, `step` is what a ruler snaps to and `five` are the values
    somebody looked at side by side. `tried` are the values of a choice that are worth seeing so; any other that ComfyUI knows is
    taken too. The tested value stands in the graph and nowhere else.
    One that is `inside` lies outside only when somebody asks for it by name."""

    id: str
    low: float = 0
    high: float = 0
    step: float = 0
    tried: tuple[str, ...] = ()
    inside: bool = False
    five: tuple[float, ...] = ()

    @property
    def is_number(self) -> bool:
        return not self.tried

    def fitted(self, value: Any, known: Iterable[str] = ()) -> Any:
        """The nearest value this model can draw with."""
        return self._number(value) if self.is_number else self._one_of(value, [*known] or [*self.tried])

    def _number(self, value: Any) -> float | int:
        """As it was said. Only a parameter that counts whole things keeps to its steps."""
        number = min(max(as_number(self.id, value), self.low), self.high)
        return self._on_a_step(number) if float(self.step).is_integer() else whole(round(number, 4))

    def _on_a_step(self, number: float) -> float | int:
        return whole(round(self.low + round((number - self.low) / self.step) * self.step, 4))

    def _one_of(self, value: Any, known: list[str]) -> str:
        if value in known:
            return value
        wanted = str(value).strip().lower().replace(" ", "_")
        if wanted not in known:
            raise Trouble("not_a_choice", argument=self.id, given=value, choices=", ".join(dict.fromkeys([*near(wanted, known), *self.tried])))
        return wanted

    def spread(self, tested: Any = None, now: Any = None) -> list[Any]:
        """Five values worth seeing: those somebody looked at, else five at even distances. The tested one is always among them, and so is
        `now` unless it lies so close to the tested one that nobody could tell the two pictures apart."""
        if not self.is_number:
            return [*dict.fromkeys([*(value for value in (tested, now) if value in self.tried or value is not None and value == now), *self.tried])][:5]
        places = [*self.five] or [self._on_a_step(self.low + (self.high - self.low) * share / 4) for share in range(5)]
        apart = (self.high - self.low) / 10
        kept: list[float] = []
        for value in (tested, now):
            if value is None or any(abs(value - other) < apart - 1e-9 for other in kept):
                continue
            free = [place for place in places if place not in kept]
            places[places.index(min(free, key=lambda place: abs(place - value)))] = value
            kept.append(value)
        return sorted({whole(float(place)) for place in places})


def with_facts(settings: dict[str, Any], facts: Mapping[str, Any]) -> dict[str, Any]:
    """The settings one of several pictures was drawn with. `facts` says what sets it apart."""
    changed = {name: value for name, value in facts.items() if name in settings}
    if "strength" in facts and "strength" not in settings:
        changed["styles"] = [{**style, "strength": facts["strength"]} if style["name"] == facts.get("style", style["name"]) else style for style in settings.get("styles", [])]
    return {**settings, **changed}


def same_number(one: Any, other: Any) -> bool:
    try:
        return float(one) == float(other)
    except (TypeError, ValueError):
        return False


def within(value: Any, ends: Iterable[Any]) -> bool:
    """Whether a node takes this number. One that names no ends takes any."""
    low, high = [*ends] or (value, value)
    return low <= float(value) <= high


def as_number(name: str, value: Any) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            raise ValueError
        return number
    except (TypeError, ValueError):
        raise Trouble("wrong_argument", argument=name, wanted="number", given=str(value)[:80]) from None


def whole(number: float) -> float | int:
    return int(number) if float(number).is_integer() else number


def fitted_size(width: Any, height: Any, dials: Mapping[str, Dial], pixels: tuple[int, ...]) -> dict[str, int]:
    """The nearest size this model draws well, in the same proportion: neither too many pixels for it nor too few, and no side too long."""
    wide, high = (max(as_number(name, value), 1) for name, value in zip(SIZE, (width, height)))
    fewest, most = pixels or (0, float("inf"))
    scale = min(max(1, sqrt(fewest / (wide * high))), sqrt(most / (wide * high)))
    scale = min(scale, *(dials[name].high / side for name, side in zip(SIZE, (wide, high))))
    return {name: int(dials[name].fitted(side * scale)) for name, side in zip(SIZE, (wide, high))}
