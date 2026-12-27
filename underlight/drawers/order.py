from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from ..hub import Call
from ..models import catalogue
from . import search
from .families import Family
from .files import same
from .fit import Fit
from .hand import Hand, choice_for, painter
from .library import Library, Thing
from .word_styles import word_styles

_STATES = {"fits": 0, "unsure": 1, "other": 2}
Shown = Callable[[Thing], bool]


@dataclass(frozen=True)
class Style:
    thing: Thing
    fit: Fit
    worn: float | None
    used: float


@dataclass(frozen=True)
class Base:
    """`way`: it is in hand, the desk has a card for exactly this file, for its kind, or none, so that it is for the node graph."""

    thing: Thing
    family: Family | None
    way: Literal["in_hand", "ready", "same_kind", "nodes"]
    choice: str
    used: float
    draws: bool = True
    """False for a model of our list that does something else, such as editing."""


def styles(call: Call, lib: Library, hand: Hand, words: str, patience: float, shown: Shown = lambda thing: True) -> tuple[list[Style], int]:
    """Worn ones first, then those that fit, then the rest, and last what is no style. Among equals the better answer to the words, then the last used, those with a picture, the newest."""
    things, unread = lib.look(call, "style", patience)
    # A node of the graph loads files only; the desk also knows styles that are words.
    things = [*things, *(style for style in word_styles(call) if hand.card and hand.fit(lib, style).state == "fits")]
    wanted = search.words(words)
    worn = {same(style["name"]): style.get("strength", 1.0) for style in hand.styles}
    found = []
    for thing in things:
        score = search.score(wanted, thing.fields) if wanted else 1
        if not score:
            continue
        style = Style(thing, hand.fit(lib, thing), worn.get(same(thing.file.name)), lib.used(thing.file.name))
        found.append(((style.worn is None, thing.facts.helper, _STATES[style.fit.state], not thing.read, -score, -style.used, not shown(thing), -thing.file.changed), style))
    return [style for _, style in sorted(found, key=lambda one: one[0])], unread


def bases(call: Call, lib: Library, hand: Hand, words: str, patience: float, shown: Shown = lambda thing: True) -> tuple[list[Base], int]:
    things, unread = lib.look(call, "base", patience)
    wanted = search.words(words)
    painters = {file for bundle in catalogue()["bundles"].values() if "family" in bundle for file in bundle["files"]}
    drawing = {file for bundle in catalogue()["bundles"].values() if "draw" in bundle["jobs"] for file in bundle["files"]}
    do_else = {catalogue()["files"][file]["name"] for file in painters - drawing}
    others = {file["name"] for id, file in catalogue()["files"].items() if id not in painters}
    in_hand = same(hand.thing.file.name) if hand.thing else ""
    ways = ("in_hand", "ready", "same_kind", "nodes")
    found = []
    for thing in things:
        family = lib.family(thing)
        fields = (*thing.fields, (2, search.plain(family.name))) if family else thing.fields
        score = search.score(wanted, fields) if wanted else 1
        if not score or thing.file.path.name in others:
            continue
        draws = thing.file.path.name not in do_else
        choice = choice_for(call, thing, family) if thing.file.shelf == "diffusion_models" else None
        way = "in_hand" if same(thing.file.name) == in_hand else "nodes" if choice is None else "ready" if painter(choice) == thing.file.path.name else "same_kind" if draws else "nodes"
        base = Base(thing, family, way, choice.id if choice else "", lib.used(thing.file.name), draws)
        found.append(((ways.index(way), -score, -base.used, not shown(thing), -thing.file.changed), base))
    return [base for _, base in sorted(found, key=lambda one: one[0])], unread
