from __future__ import annotations

import re
from functools import lru_cache
from statistics import median
from typing import TYPE_CHECKING, Any

from ..hub import Call, sheets
from ..hub.comfy import Comfy

if TYPE_CHECKING:
    from .shelf import Choice

_SEEN = 40


def own(call: Call, card: str, choice: str, pace: str = "") -> float:
    """Seconds this computer usually took for the same work, or 0 when it has not done it yet."""
    took = [
        version.seconds for paper in sheets.recent(call, _SEEN) for version in reversed(paper.versions)
        if version.state == "done" and version.seconds and (version.card, version.choice, version.settings.get("pace", "")) == (card, choice, pace)
    ]
    return round(median(took[:5]), 1) if took else 0


def measured(call: Call, seconds: dict[str, float]) -> tuple[str, float]:
    """The graphics card in this computer and its measured seconds, if one like it was measured."""
    name = _graphics_card(call.comfy) if call.comfy else ""
    return next(((card, took) for card, took in seconds.items() if re.search(rf"\b{re.escape(card)}\b(?! *(ti|super|laptop|d\b))", name, re.I)), ("", 0))


def expected(call: Call, card: str, choice: Choice, pace: str = "") -> float:
    return own(call, card, choice.id, pace) or measured(call, choice.seconds)[1]


def told(call: Call, card: str, choice: Choice, pace: str = "") -> dict[str, Any]:
    if took := own(call, card, choice.id, pace):
        return {"seconds": took, "time": call.say("cards.time.own", seconds=_plain(took))}
    like, took = measured(call, choice.seconds)
    if took:
        return {"seconds": took, "time": call.say("cards.time.like", seconds=_plain(took), card=like)}
    return {"time": call.say("cards.time.unknown", size=choice.smallest_card)}


def _plain(seconds: float) -> str:
    return f"{seconds:.0f}" if seconds >= 10 else f"{seconds:g}"


@lru_cache(maxsize=None)
def _graphics_card(comfy: Comfy) -> str:
    devices = comfy.get("/system_stats").get("devices") or [{}]
    return str(devices[0].get("name", ""))
