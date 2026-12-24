"""What was asked for or stands on a sheet and cannot be drawn here, what is used in its place, and why. The page, the editor and the answer to an AI tell it from here."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from ..hub import Call, Trouble
from . import dials, holding
from .shelf import Card, Choice

Known = Mapping[str, Iterable[Any]]


@dataclass(frozen=True)
class Brought:
    """`was` and `now` hold one value, or width and height for `size`. `why` is the end of a text `cards.brought.<why>`."""

    name: str
    was: dict[str, Any]
    now: dict[str, Any]
    why: str

    def line(self, call: Call) -> str:
        was, now = (" × ".join(map(short, values.values())) for values in (self.was, self.now))
        return call.say(f"cards.brought.{self.why}", given=was, now=now)

    def sentence(self, call: Call, card: Card) -> str:
        return call.say("cards.brought", setting=holding.name_of(call, card, self.name), why=self.line(call))


def usable(card: Card, choice: Choice, given: Mapping[str, Any], known: Known) -> tuple[dict[str, Any], dict[str, list[Any]], set[str]]:
    """The same settings with the tested value wherever this ComfyUI does not know the one that is given, and the names of those.
    A tested file that is not here either stays: the editor shows its box as missing."""
    given, here, swapped = card.spelled_out(given, choice), {name: [*values] for name, values in known.items()}, set()
    tested = card.tested(choice)
    for dial in choice.dials:
        if dial.is_number:
            continue
        listed = here.get(dial.id) or [*dial.tried]
        if tested[dial.id] not in listed:
            tested[dial.id] = next((value for value in dial.tried if value in listed), tested[dial.id])
        if given.get(dial.id) is not None and not _knows(dial, given[dial.id], listed):
            swapped.add(dial.id)
        here[dial.id] = listed if tested[dial.id] in listed else [*listed, tested[dial.id]]
    controls = {control.id: control for control in card.own_controls(choice)}
    swapped |= {name for name, control in controls.items() if control.kind == "choice" and given.get(name) is not None and given[name] not in control.options}
    numbers = [dial.id for dial in choice.dials if dial.is_number] + [name for name, control in controls.items() if control.kind in ("number", "seed")]
    swapped |= {name for name in numbers if given.get(name) is not None and not is_number(given[name])}
    defaults = {**{name: control.default for name, control in controls.items()}, **tested}
    return {**given, **{name: defaults[name] for name in swapped}}, here, swapped


def settled(card: Card, choice: Choice, given: Mapping[str, Any], known: Known, drawn: Iterable[Mapping[str, Any]] = ()) -> tuple[dict[str, Any], list[Brought]]:
    """Every setting with the value it is drawn with here, whatever stood there."""
    taken, here, swapped = usable(card, choice, given, known)
    now = card.settings(taken, choice, here, drawn)
    return now, between(card, choice, card.spelled_out(given, choice), now, swapped)


def between(card: Card, choice: Choice, given: Mapping[str, Any], now: Mapping[str, Any], swapped: Iterable[str] = ()) -> list[Brought]:
    """What came out differently. Width and height are one thing."""
    swapped, found = {*swapped}, []
    moved = [name for name, value in given.items() if value is not None and name in now and (name in swapped or is_number(value) and is_number(now[name]) and not dials.same_number(value, now[name]))]
    if {*dials.SIZE} & {*moved}:
        sides = {**card.tested(choice), **given}
        found.append(Brought("size", {side: sides[side] for side in dials.SIZE}, {side: now[side] for side in dials.SIZE}, "nearest"))
    for name in moved:
        if name not in dials.SIZE and now[name] is not None and given[name] != now[name]:
            found.append(Brought(name, {name: given[name]}, {name: now[name]}, _why(card, choice, name, given[name], now[name])))
    return found


def past_the_ends(call: Call, card: Card, choice: Choice, settings: Mapping[str, Any]) -> dict[str, str]:
    """Numbers that a picture was drawn with once and that stay, though the ruler ends before them."""
    rulers = (*(dial for dial in choice.dials if dial.is_number), *(control for control in card.own_controls(choice) if control.kind == "number"))
    reach = {one.id: one for one in rulers if one.id not in dials.SIZE and one.high > one.low}
    return {name: call.say("cards.past_the_end", low=one.low, high=one.high) for name, one in reach.items() if is_number(settings.get(name)) and not one.low <= float(settings[name]) <= one.high}


def told(call: Call, card: Card, brought: list[Brought]) -> dict[str, Any]:
    """One fact and one sentence for whoever asked for the drawing. Where several were asked for, all that came out differently."""
    now: dict[str, list[Any]] = {}
    for one in brought:
        for name, value in one.now.items():
            now.setdefault(name, []).append(value)
    return {"brought_to": {name: values[0] if len(values) == 1 else values for name, values in now.items()}, "brought_because": " ".join(one.sentence(call, card) for one in brought)} if brought else {}


def short(value: Any) -> str:
    """What stands on a sheet may come out of anybody's file."""
    text = " ".join(str(value).split())
    return text if len(text) <= 40 else text[:39] + "…"


def together(brought: list[Brought]) -> dict[str, Any]:
    return {name: value for one in brought for name, value in one.now.items()}


def _why(card: Card, choice: Choice, name: str, was: Any, now: Any) -> str:
    dial = choice.dial(name)
    if not is_number(now):
        return "lacks"
    if not is_number(was):
        return "unread"
    if dial and dial.low <= float(was) <= dial.high:
        return "nearest"
    return ("least" if float(now) > float(was) else "most") + ("" if dial else ".card")


def _knows(dial: dials.Dial, value: Any, listed: list[Any]) -> bool:
    try:
        return dial.fitted(value, listed) in listed
    except Trouble:
        return False


def is_number(value: Any) -> bool:
    try:
        dials.as_number("", value)
    except Trouble:
        return False
    return True
