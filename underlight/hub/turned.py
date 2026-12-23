"""What was turned on a sheet and is not drawn yet: values and words, each with who turned it and why.

It lies on the version it goes on from, as `turned`: `{"cfg": {"to": 6, "was": 4.5, "by": "person", "why": "", "held": true, "over": None}}`.
`was` is what the next picture had started with, `over` what somebody else had turned before. It is gone once it was drawn or taken back.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .sheets import Sheet, Version

PERSON = "person"
WORDS = ("idea", "prompt")
SIZE = ("width", "height")
LET_GO = 0.7
"""A hand that has not moved for this long is done for the moment."""
_LOST = 5
_LONGEST = 160
Turned = dict[str, dict[str, Any]]


def alike(one: Any, other: Any) -> bool:
    """A browser makes 7.800000000000001 of 7.8."""
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in (one, other)):
        return bool(one == other)
    return abs(one - other) < 1e-6


def turn(turned: Turned, values: Mapping[str, Any], start: Mapping[str, Any], by: str = PERSON, why: str = "", held: bool = False) -> Turned:
    """`start` are the values the next picture begins with when nothing is turned. The last hand on a value wins."""
    new = dict(turned)
    if "idea" in values and "prompt" not in values:
        new.pop("prompt", None)  # it was written for other words
    for name, value in values.items():
        before, was = new.pop(name, None), start.get(name)
        over = before if before and before["by"] != by else before["over"] if before else None
        mine = {"to": value, "was": was, "by": by, "why": why, "held": held or by == PERSON, "over": over and {**over, "over": None}}
        # Putting back what somebody else turned is a decision too, and stays. Turning to and fro is none.
        if not alike(value, was) or (over and by == PERSON) or (name == "prompt" and "idea" in new):
            new[name] = mine
    if "idea" in values and "idea" not in new and new.get("prompt", {}).get("to") == start.get("prompt"):
        new.pop("prompt", None)
    return new


def let_go(turned: Turned, names: Iterable[str]) -> Turned:
    """The person takes their hand off: what an AI had turned before counts again."""
    new = dict(turned)
    for name in names:
        if (its := new.get(name)) and its["held"]:
            new.pop(name)
            if its["over"] and its["over"]["to"] != its["was"]:
                new[name] = its["over"]
    return new


def left(turned: Turned, drawn: Version, known: Turned | None = None) -> Turned:
    """What is still not drawn after a new version. `known` is what was turned when that version was begun: all of it was taken in or changed on purpose.
    Without it only what the version shows counts as drawn."""
    now = {**drawn.settings, "model": drawn.choice, "idea": drawn.idea, "prompt": drawn.prompt}
    later = {name: its for name, its in turned.items() if (known is None or known.get(name) != its) and not alike(its["to"], now.get(name))}
    return {name: {**its, "was": now.get(name), "over": None} for name, its in later.items()}


def joined(before: Turned, after: Turned) -> Turned:
    """Two rounds of turning as one, for a picture between them that was given up."""
    new = {name: its for name, its in before.items() if name not in after}
    for name, its in after.items():
        its = {**its, "was": before.get(name, its)["was"]}
        if not alike(its["to"], its["was"]):
            new[name] = its
    return new


def values(turned: Turned) -> dict[str, Any]:
    return {name: its["to"] for name, its in turned.items() if name not in (*WORDS, "model")}


def held(turned: Turned) -> list[str]:
    return [name for name, its in turned.items() if its["held"] and name not in WORDS]


def line(turned: Turned) -> str:
    """One line for an AI: the last state, no history."""
    said = []
    if set(SIZE) <= turned.keys():
        wide, high = (turned[name] for name in SIZE)
        said.append(_said("size", {**wide, "to": f"{wide['to']}x{high['to']}", "was": f"{wide['was']}x{high['was']}"}))
    said += [_said(name, its) for name, its in turned.items() if not (name in SIZE and set(SIZE) <= turned.keys())]
    return "; ".join(said)


def state(paper: Sheet) -> str:
    """How a sheet stands, to know whether somebody has heard it."""
    version = paper.version()
    return f"{version.id} {version.state} {paper.turns}"


def _said(name: str, its: dict[str, Any]) -> str:
    by = f"by {'the person' if its['by'] == PERSON else its['by'] or 'an AI'}" + (", asked for by the person" if its["held"] and its["by"] != PERSON else "") + (f" ({its['why']})" if its["why"] else "")
    if name in WORDS:
        words = str(its["to"])
        return f"the {name} is now “{words if len(words) <= _LONGEST else words[:_LONGEST] + '…'}”, {by}"
    if isinstance(its["to"], (list, dict)):
        return f"{name} {', '.join(_worn(one) for one in its['to']) or 'none'}, {by}"
    return f"{name} {its['to']} kept, {by}" if its["to"] == its["was"] else f"{name} {its['was']} to {its['to']}, {by}"


def _worn(style: Any) -> str:
    return f"{str(style.get('name', style.get('id', ''))).replace(chr(92), '/').rsplit('/', 1)[-1].removesuffix('.safetensors')} {style.get('strength', '')}".strip() if isinstance(style, dict) else str(style)


_moved = threading.Condition()
_hands: dict[str, tuple[int, float, bool]] = {}
_heard: dict[tuple[str, str], str] = {}


def moves(sheet: str, still: bool) -> None:
    """The person's hand is on a value of this sheet, or has just let go of it."""
    with _moved:
        _hands[sheet] = (_hands.get(sheet, (0,))[0] + 1, time.monotonic(), still)
        _moved.notify_all()


def count(sheet: str) -> int:
    return _hands.get(sheet, (0,))[0]


def rests(sheet: str, seconds: float = LET_GO) -> float:
    """Seconds until the hand on this sheet counts as let go, 0 when it does. A page that closed in the middle of a drag never says so."""
    _, at, still = _hands.get(sheet, (0, float("-inf"), False))
    return max(0.0, at + (_LOST if still else seconds) - time.monotonic())


def wait_for_hand(sheet: str, since: int, seconds: float, unless: Callable[[], bool] = lambda: False) -> bool:
    """Wait until the person has turned something after `since` and let go, or until `unless` is true."""
    until = time.monotonic() + seconds
    with _moved:
        while (left_over := until - time.monotonic()) > 0:
            resting = rests(sheet)
            if count(sheet) != since and not resting:
                return True
            if unless():
                return False
            _moved.wait(min(left_over, resting or 1))
        return False


def told_before(who: str, sheet: str, state: str) -> bool:
    return bool(who) and _heard.get((who, sheet)) == state


def tells(who: str, sheet: str, state: str) -> None:
    """This chat knows now how the sheet stands."""
    if who:
        _heard[who, sheet] = state
