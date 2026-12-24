from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from functools import lru_cache
from itertools import islice
from math import prod
from statistics import median_low
from typing import TYPE_CHECKING, Any

from ..hub import Call, Comfy, sheets
from ..machine import computer
from ..models import RUNS, fit, fit_said
from .dials import with_facts

if TYPE_CHECKING:
    from .shelf import Card, Choice

_SEEN = 40
_weights: dict[str, Callable[[dict[str, Any]], float]] = {}
_lengths: dict[str, Callable[[Any, tuple[int, int]], float]] = {}
_BESIDE = 0.12
"""The share of a picture's time that reads the words and turns the result into pixels, whatever the steps."""
_LARGE = 12_000_000


def weighs(*cards: str) -> Callable[[Callable[[dict[str, Any]], float]], Callable[[dict[str, Any]], float]]:
    """Offer a function that says how much a card's own settings make of the work, 1 for the ones its seconds were measured with. A clip gets longer with every second of it."""

    def register(function: Callable[[dict[str, Any]], float]) -> Callable[[dict[str, Any]], float]:
        _weights.update(dict.fromkeys(cards, function))
        return function

    return register


def lengthens(setting: str) -> Callable[[Callable[[Any, tuple[int, int]], float]], Callable[[Any, tuple[int, int]], float]]:
    """Offer a function that says from the value of a setting and the size of the picture it is made from how many times the work of one there is."""

    def register(function: Callable[[Any, tuple[int, int]], float]) -> Callable[[Any, tuple[int, int]], float]:
        _lengths[setting] = function
        return function

    return register


def work(card: Card, choice: Choice, each: Sequence[dict[str, Any]]) -> float:
    """How much there is to do for one picture with each of these settings, beside one with the tested values: more steps and more pixels take longer in proportion, and a model made for CFG 1 reads every step twice above it."""
    tested = card.tested(choice)
    turned = [name for name in ("steps", "width", "height") if name in tested]
    own = _weights.get(card.id, lambda settings: 1)
    twice = tested.get("cfg") == 1
    return _BESIDE + (1 - _BESIDE) * sum(own(settings) * (2 if twice and settings.get("cfg", 1) > 1 else 1) * prod(settings.get(name, tested[name]) / tested[name] for name in turned) for settings in each)


def more(settings: dict[str, Any], size: tuple[int, int]) -> float:
    """Places are drawn one after the other, and enlarging takes as long as its result is large, beside 12 megapixels."""
    places, grown = settings.get("places"), settings.get("scale")
    places = len(places) if isinstance(places, list) else places or 1
    own = prod(says(settings[name], size) for name, says in _lengths.items() if settings.get(name) and all(size))
    return own * max(places, 1) * (grown**2 * prod(size) / _LARGE if isinstance(grown, (int, float)) and all(size) else 1)


def _each(card: Card, choice: Choice, version: sheets.Version) -> list[dict[str, Any]]:
    """The settings of every picture that was drawn for a version."""
    settings = {**card.tested(choice), **card.spelled_out(version.settings, choice)}
    several = [with_facts(settings, piece.facts) for piece in sheets.tried(version)]
    return several if any(one != settings for one in several) else [settings]


def _took(call: Call, card: Card, choice: Choice) -> list[float]:
    """Seconds this computer took for each of the last five pictures, as if they had been drawn with the tested values."""
    took = (
        version.seconds / work(card, choice, _each(card, choice, version)) / more(version.settings, size_of_source(paper, version))
        for paper in sheets.recent(call, _SEEN) for version in reversed(paper.versions)
        if version.state == "done" and version.seconds and (version.card, version.choice) == (card.id, choice.id) and not _was_enlarged(version)
    )
    return [*islice(took, 5)]


def _was_enlarged(version: sheets.Version) -> bool:
    """In the same run, so that its seconds say nothing about one picture of the card."""
    return bool(version.batch) and version.width > version.settings.get("width", version.width)


def own(call: Call, card: Card, choice: Choice) -> tuple[float, bool]:
    """Seconds this computer usually takes for one picture with the tested values, or 0 when it has not drawn one yet, and whether that is
    sure. A single picture may hold the loading of the model, so of an even number the quicker one in the middle counts."""
    took = _took(call, card, choice)
    return median_low(took or [0]), len(took) > 1


def _known(call: Call, card: Card, choice: Choice) -> tuple[float, str]:
    """The seconds of this computer and what is said of them. A single picture gives way to a measurement on the same graphics card."""
    here, sure = own(call, card, choice)
    if sure or here and not measured(call, choice.seconds)[1]:
        return here, "own" if sure else "once"
    return 0, ""


def at_best(call: Call, card: Card, choice: Choice, settings: dict[str, Any], size: tuple[int, int] = (0, 0)) -> float:
    """Seconds for one picture with these settings once the model is loaded, or 0 when this computer has not drawn one yet. The first of
    a day contains the loading, so the fastest one counts."""
    if (all_steps := card.timed(call, settings)) is not None:
        return all_steps
    return min(_took(call, card, choice) or [0]) * work(card, choice, [settings]) * more(settings, size)


def size_of_source(paper: sheets.Sheet, version: sheets.Version) -> tuple[int, int]:
    """Of the picture a version was made from."""
    before = next((one for one in paper.versions if one.id == version.source), version)
    return before.width, before.height


def measured(call: Call, seconds: dict[str, float]) -> tuple[str, float]:
    """The graphics card in this computer and its measured seconds, if one like it was measured."""
    name = _graphics_card(call.comfy) if call.comfy else ""
    return next(((card, took) for card, took in seconds.items() if re.search(rf"\b{re.escape(card)}\b(?! *(ti|super|laptop|d\b))", name, re.I)), ("", 0))


def expected(call: Call, card: Card, choice: Choice, *each: dict[str, Any], size: tuple[int, int] = (0, 0)) -> float:
    """Seconds for one picture with each of these settings, drawn as one job. `size` is that of the picture it is made from."""
    if (all_steps := card.timed(call, *each)) is not None:
        return all_steps
    larger = more(each[0] if each else {}, size)
    return round((_known(call, card, choice)[0] or measured(call, choice.seconds)[1] / more(choice.measured_with, size)) * work(card, choice, each) * larger, 1)


def told(call: Call, card: Card, choice: Choice, *each: dict[str, Any]) -> dict[str, Any]:
    """The time these values take, in a sentence that says where it is known from."""
    here, known = _known(call, card, choice)
    seconds = expected(call, card, choice, *(one or ({} if here else choice.measured_with) for one in each or ({},)))
    if here or seconds and card.timed(call, *each) is not None:
        return {"seconds": seconds, "time": call.say(f"cards.time.{known or 'own'}", seconds=_plain(seconds))}
    if lacks := _lacks(call, choice):
        return {"time": lacks}
    if seconds:
        return {"seconds": seconds, "time": call.say("cards.time.like", seconds=_plain(seconds), card=measured(call, choice.seconds)[0])}
    unsure = [fit_said(call, choice.model)] if choice.model and choice.smallest_card and fit(call, choice.model) == "unknown" else []
    return {"time": ("" if call.language in ("zh-Hans", "zh-Hant", "ja") else " ").join([_tried(call, choice), *unsure])}


SMALL = 12
"""Whoever has a card of this memory or less asks whether it fits. What was only run on a larger one says so."""


def _lacks(call: Call, choice: Choice) -> str:
    """What this computer has too little of. A computer that has drawn with it is not asked."""
    if not choice.model:
        return ""
    if fit(call, choice.model) not in RUNS:
        return fit_said(call, choice.model)
    has = computer().card_gb
    return call.say("models.fits.smaller", least=choice.smallest_card, card=has) if has and has < choice.smallest_card <= SMALL else ""


def _tried(call: Call, choice: Choice) -> str:
    if not choice.model:
        return call.say("cards.time.first")
    if not choice.smallest_card:
        return call.say("cards.time.untried")
    if choice.smallest_card <= SMALL:
        return call.say("cards.time.unknown", size=choice.smallest_card)
    return call.say("cards.time.large" if choice.took_gb else "cards.time.large.unmeasured", size=choice.smallest_card, **({"took": f"{choice.took_gb:g}"} if choice.took_gb else {}))


def _plain(seconds: float) -> str:
    return f"{seconds:.0f}" if seconds >= 10 else f"{seconds:g}"


@lru_cache(maxsize=None)
def _graphics_card(comfy: Comfy) -> str:
    devices = comfy.get("/system_stats").get("devices") or [{}]
    return str(devices[0].get("name", ""))
