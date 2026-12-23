"""What stays from one version of a sheet to the next, and what the person holds in their own hand."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from ..hub import Call, sheets
from . import wearing
from .dials import SIZE
from .shelf import Card, Choice

STARTING_CARD = "text_to_picture"


@dataclass(frozen=True)
class Before:
    """The version a new one goes on from, in the names of today. `settings` are what the next one starts with, `drew` what this one was drawn with."""

    version: sheets.Version
    choice: Choice
    drew: dict[str, Any] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)
    held: tuple[str, ...] = ()
    on_top: bool = True


def before(paper: sheets.Sheet | None, card: Card) -> Before | None:
    """The newest version this card drew, going back from the one on top."""
    for version in _back(paper) if paper and paper.now else ():
        choice = card.like(version) if version.card == card.id else None
        if choice:
            # A version from before the card had a setting was drawn with its tested value.
            drew = {**card.tested(choice), **card.spelled_out(version.settings, choice)}
            return Before(version, choice, drew, {**drew, **version.given_back}, names(card, choice, version.touched), version.id == paper.now)
    return None


def of_every_card(paper: sheets.Sheet) -> list[tuple[Card, Before]]:
    """The newest version of each card a sheet went through, the one on top first."""
    from .shelf import cards

    drew = dict.fromkeys(version.card for version in _back(paper) if version.card in cards()) if paper.now else {}
    return [(cards()[name], its) for name in drew if (its := before(paper, cards()[name]))]


def said(card: Card, choice: Choice, given: Iterable[Any]) -> tuple[str, ...]:
    """The settings somebody named, or a trouble when this model has none of that name."""
    meant = names(card, choice, (str(name).strip().lower() for name in given))
    card.settings({name: None for name in meant if name != "model"}, choice)
    return meant


def names(card: Card, choice: Choice, said: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(real for name in said for real in card.real_names(name, choice)))


def carried(before: Before, card: Card, choice: Choice, same_place: bool) -> dict[str, Any]:
    """The same model goes on with everything, another one with what means the same to it: the size, and what the person holds.
    On another place of a picture only the person's own go on."""
    own = {dial.id for dial in choice.dials} | {control.id for control in card.own_controls()}
    if choice.id == before.choice.id:
        kept = own | {*wearing.NAMES} if same_place else own & {*before.held}
    else:
        kept = own & {*SIZE, *before.held}
    return {name: value for name, value in before.settings.items() if name in kept and name != "seed"}


def start_of(paper: sheets.Sheet, card: Card, version: sheets.Version, name: str) -> Any:
    """What a setting was before the person took it, or its tested value when nobody else ever set it."""
    choice = card.choice(version.choice)
    tested = {**card.settings({}, choice), "styles": [], "base": ""}
    until = [one.id for one in paper.versions].index(version.id)
    for older in reversed(paper.versions[: until + 1]):
        if older.card == card.id and older.choice == version.choice and name not in names(card, choice, older.touched):
            settings = {**card.spelled_out(older.settings, choice), **older.given_back}
            if name in settings:
                return settings[name]
    return tested.get(name)


def card_of(paper: sheets.Sheet | None, new_words: bool) -> str:
    """The card a sheet goes on with when nobody names one: what drew the version on top, or for new words the last one that draws from words alone."""
    from .shelf import cards

    if not paper or not paper.now:
        return STARTING_CARD
    known = [version.card for version in _back(paper) if version.card in cards()]
    fitting = [name for name in known if not new_words or set(cards()[name].takes.values()) == {"words"}]
    return next(iter(fitting), STARTING_CARD)


def told(call: Call, card: Card, settings: dict[str, Any], held: Iterable[str]) -> str:
    """Settings in the words of the person, for a question to them."""
    said = []
    held = [*held]
    if {*SIZE} & {*held}:
        said.append(f"{call.say('cards.dial.size')} {settings.get('width')} x {settings.get('height')}")
    for name in held:
        if name not in SIZE:
            said.append(f"{name_of(call, card, name)} {_plainly(settings.get(name))}".strip())
    return ", ".join(said)


def name_of(call: Call, card: Card, name: str) -> str:
    if name == "styles":
        return call.say("cards.dial.strength")
    if any(dial.id == name for choice in card.choices for dial in choice.dials) or name in ("size", "seed", *SIZE):
        return call.say(f"cards.dial.{'size' if name in SIZE else name}")
    return call.say("cards.dial.model" if name == "model" else "cards.dial.base" if name == "base" else f"card.{card.id}.{name}")


def _plainly(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(f"{str(one.get('name', '')).replace(chr(92), '/').rsplit('/', 1)[-1].rsplit('.', 1)[0]} {one.get('strength', '')}" for one in value if isinstance(one, dict))
    return "" if value is None else str(value)


def _back(paper: sheets.Sheet) -> Iterator[sheets.Version]:
    version = paper.version()
    seen: set[str] = set()
    while version.id not in seen:
        yield version
        seen.add(version.id)
        if not version.source or version.source not in {one.id for one in paper.versions}:
            return
        version = paper.version(version.source)
