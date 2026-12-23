from __future__ import annotations

import re
from functools import lru_cache
from statistics import median
from typing import TYPE_CHECKING, Any

from ..hub import Call, sheets
from ..hub.comfy import Comfy

if TYPE_CHECKING:
    from .shelf import Card, Choice

_SEEN = 40
_BESIDE = 0.12
"""The share of a picture's time that reads the words and turns the result into pixels, whatever the steps."""


def work(card: Card, choice: Choice, settings: dict[str, Any], pictures: int = 1) -> float:
    """How much there is to do beside one picture with the tested values: more steps and more pixels take longer in proportion."""
    tested = card.tested(choice)
    values = {**tested, **{name: value for name, value in settings.items() if name in tested}}
    more = 1.0
    for name in ("steps", *(("width", "height") if "width" in tested else ())):
        if name in tested:
            more *= values[name] / tested[name]
    return _BESIDE + (1 - _BESIDE) * more * pictures


def own(call: Call, card: Card, choice: Choice) -> float:
    """Seconds this computer usually took for one picture with the tested values, or 0 when it has not drawn one yet."""
    took = [
        version.seconds / work(card, choice, card.spelled_out(version.settings, choice), max(len(version.pieces), 1))
        for paper in sheets.recent(call, _SEEN) for version in reversed(paper.versions)
        if version.state == "done" and version.seconds and (version.card, version.choice) == (card.id, choice.id)
    ]
    return median(took[:5]) if took else 0


def measured(call: Call, seconds: dict[str, float]) -> tuple[str, float]:
    """The graphics card in this computer and its measured seconds, if one like it was measured."""
    name = _graphics_card(call.comfy) if call.comfy else ""
    return next(((card, took) for card, took in seconds.items() if re.search(rf"\b{re.escape(card)}\b(?! *(ti|super|laptop|d\b))", name, re.I)), ("", 0))


def expected(call: Call, card: Card, choice: Choice, settings: dict[str, Any], pictures: int = 1) -> float:
    return round((own(call, card, choice) or measured(call, choice.seconds)[1]) * work(card, choice, settings, pictures), 1)


def told(call: Call, card: Card, choice: Choice, settings: dict[str, Any] = {}, pictures: int = 1) -> dict[str, Any]:
    """The time these values take, in a sentence that says where it is known from."""
    seconds = expected(call, card, choice, settings, pictures)
    if own(call, card, choice):
        return {"seconds": seconds, "time": call.say("cards.time.own", seconds=_plain(seconds))}
    if seconds:
        return {"seconds": seconds, "time": call.say("cards.time.like", seconds=_plain(seconds), card=measured(call, choice.seconds)[0])}
    return {"time": call.say("cards.time.unknown", size=choice.smallest_card)}


def _plain(seconds: float) -> str:
    return f"{seconds:.0f}" if seconds >= 10 else f"{seconds:g}"


@lru_cache(maxsize=None)
def _graphics_card(comfy: Comfy) -> str:
    devices = comfy.get("/system_stats").get("devices") or [{}]
    return str(devices[0].get("name", ""))
