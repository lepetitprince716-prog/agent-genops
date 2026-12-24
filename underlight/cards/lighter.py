"""The same picture with less of the graphics card's memory, for a drawing that did not fit into it."""
from __future__ import annotations

from typing import Any

from ..hub import Call, Repair, Trouble, sheets
from ..models import RUNS, called, files, fit, missing
from . import dials, shelf
from .dials import SIZE

LESS, NOTICEABLE = 0.75, 0.9


def lighter(call: Call, sheet: str, version: str, step: str) -> Trouble | None:
    """What is left to try, the smallest change first. Nothing for a picture that no card drew."""
    drew = sheets.read(call, sheet).version(version)
    card = shelf.cards().get(drew.card)
    choice = next((one for one in card.choices if one.id == drew.choice), None) if card else None
    if choice is None:
        return None
    again = {"card": card.id, "sheet": f"{sheet}/{version}"}
    if step != "loading" and (size := _smaller(choice, drew.settings)):
        return Trouble("card_full_smaller", Repair("make", {**again, "settings": size}), **size)
    if other := _leaner(call, card, choice):
        return Trouble("card_full_leaner", Repair("make", {**again, "idea": drew.idea, "model": other.id, "settings": {name: drew.settings[name] for name in SIZE if other.dial(name) and name in drew.settings}}), model=called(other.model))
    return Trouble("card_full_least")


def _smaller(choice: shelf.Choice, drew: dict[str, Any]) -> dict[str, int]:
    sides = [drew.get(name) for name in SIZE]
    if not all(isinstance(side, int) and side > 0 and choice.dial(name) for name, side in zip(SIZE, sides)):
        return {}
    size = dials.fitted_size(*(side * LESS ** 0.5 for side in sides), {name: choice.dial(name) for name in SIZE}, choice.pixels)
    return size if size["width"] * size["height"] < sides[0] * sides[1] * NOTICEABLE else {}


def _leaner(call: Call, card: shelf.Card, choice: shelf.Choice) -> shelf.Choice | None:
    """ComfyUI loads one file of a model after the other, so the largest one tells what the card has to hold."""
    if not choice.model:
        return None
    able = [one for one in card.choices if one.model and _largest(one) < _largest(choice) and fit(call, one.model) in RUNS and not one.loads(missing(call, one.model))]
    return max(able, key=_largest, default=None)


def _largest(choice: shelf.Choice) -> int:
    return max(file["bytes"] for file in files(choice.model))
