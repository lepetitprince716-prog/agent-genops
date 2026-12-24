"""What an AI is told of the values on a sheet, and what it answers with labels before its lines."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from ..cards import SIZE, batch, holding, knobs, shelf
from ..hub import Call, Trouble, sheets, turned

_LABEL = re.compile(r"^[\s>*_#-]*([A-Za-z_]+(?: ?[2-9])?)[\s*_]*[:：][\s*_]*(.*)$")
_VIEW = re.compile(r"view ?([2-4])")
_ON_TURNING = re.compile(r"^What to turn[^\n]*:\n(?:[-*] [^\n]*(?:\n|$))+", re.M)
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Values:
    """The values of a card that may be set, and what the person holds. `now` are those the next picture starts with."""

    card: shelf.Card
    model: str
    free: tuple[dict[str, Any], ...]
    held: str
    now: dict[str, Any]

    def lines(self) -> list[str]:
        return [f"{one['id'].upper()}: now {self.now.get(one['id'], one.get('tested'))}, {_reach(one)}" for one in self.free]

    def about(self) -> list[str]:
        """What the writing card of the model says about its values, and what is to be said about those of the batch."""
        return [*filter(None, (parts_of(self.card.choice(self.model).advice)[1], batch.on_turning(one["id"] for one in self.free)))]


def values_on(call: Call, sheet: str) -> Values:
    paper = sheets.read(call, sheet)
    card = shelf.card(holding.card_of(paper, False))
    before = holding.before(paper, card)
    if before is None:
        raise Trouble("nothing_to_vary", sheet=paper.title)
    result = knobs.knobs_of(replace(call, door="page", language="en"), paper.id, card.id).result
    told, many = result["knobs"], _of_the_batch(result.get("batch"), {*turned.held(before.turned)})
    styles = [one for one in told if one["id"] == "strength" and "style" in one]
    held, now = {*before.held}, {**before.settings, **({"strength": before.settings["styles"][0].get("strength")} if len(styles) == 1 else {})}
    known = [side for one in told for side in ([{"id": name, "kind": "number", **one[name]} for name in SIZE if name in one] if one["kind"] == "size" else [one])]
    free = [one for one in known if one["kind"] in ("number", "choice") and one["id"] not in (*held, "model") and "of" not in one and not (one["id"] == "strength" and (len(styles) != 1 or "styles" in held))]
    now |= {name: told_of["now"] for name, told_of in result.get("batch", {}).items() if "now" in told_of}
    return Values(card, before.model or before.choice.id, (*free, *many), holding.told(call, card, {**before.settings, **now, "model": before.model or before.choice.id}, before.held), now)


def _of_the_batch(told: dict[str, Any] | None, held: set[str]) -> list[dict[str, Any]]:
    if not told:
        return []
    variety, quality = told["variety"], told["quality"]
    known = [
        {"id": "variety", "kind": "number", "now": variety["now"], "low": variety["low"], "high": variety["high"]},
        {"id": "quality", "kind": "choice", "now": quality["now"], "all": [one["id"] for one in quality["tried"]]},
    ]
    return [one for one in known if one["id"] not in held]


def parts_of(advice: str) -> tuple[str, str]:
    """What a writing card says about the words, and what it says about the values."""
    return re.sub(r"\n{3,}", "\n\n", _ON_TURNING.sub("", advice)).strip(), "".join(_ON_TURNING.findall(advice)).strip()


def other_pictures(call: Call, card: shelf.Card, own: dict[str, Any], top: sheets.Version | None) -> batch.Batch | None:
    """What one press makes, when its other pictures want words of their own beside the first."""
    if not batch.is_for(card) or "vary" in own:
        return None
    turned_since = {name: its["to"] for name, its in top.turned.items() if name in batch.USUAL} if top else {}
    said = {name: batch.fitted(name, value) for name, value in {**turned_since, **own}.items() if name in batch.USUAL}
    its = batch.resolved(call, said, top)
    return its if its.wants_views else None


def said(answer: str, labels: Iterable[str]) -> dict[str, str]:
    """The labelled lines of an answer. Chats wrap them in fences and bold type, and some leave the labels out. What stands before the first label is under ""."""
    wanted, found, label = {*labels}, {}, ""
    for line in answer.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("```"):
            continue
        match = _LABEL.match(line)
        name = match[1].lower() if match else ""
        if (view := _VIEW.fullmatch(name)) and "views" in wanted:
            label, line = f"view {view[1]}", match[2]
        elif name in wanted:
            label, line = name, match[2]
        found.setdefault(label, []).append(line)
    return {name: "\n".join(lines).strip() for name, lines in found.items()}


def views(found: dict[str, str]) -> list[str]:
    return [found[name] for name in sorted(found) if name.startswith("view ") and found[name].strip(" .…*")]


def first_line(words: str) -> str:
    return words.split("\n")[0].rstrip("* ")


def tuned(answer: str, values: Values) -> dict[str, Any]:
    """The values, the reason and the name in an answer about values. What the model does not know is left out."""
    found = said(answer, ["why", "by", *(one["id"] for one in values.free)])
    read = {one["id"]: value for one in values.free if (value := _value(one, found.get(one["id"], ""))) is not None}
    return {"settings": {name: value for name, value in read.items() if not turned.alike(value, values.now.get(name))}, "why": first_line(found.get("why", "")), "written_by": first_line(found.get("by", ""))[:60]}


def _value(one: dict[str, Any], words: str) -> Any:
    if one["kind"] == "number":
        number = _NUMBER.search(words)
        return float(number[0]) if number and "." in number[0] else int(number[0]) if number else None
    plain = first_line(words).strip("`'\" ").lower()
    return next((choice for choice in one.get("all", ()) if str(choice).lower() == plain), None)


def _reach(one: dict[str, Any]) -> str:
    usual = f", usual {one['tested']}" if "tested" in one else ""
    if one["kind"] == "number":
        ends = f" ({one['ends'][0]} to {one['ends'][1]})" if one.get("ends") else ""
        return f"from {one['low']:g} to {one['high']:g}{ends}{usual}"
    return f"one of {', '.join(map(str, one.get('tried') or one.get('all', ())))}{usual}"
