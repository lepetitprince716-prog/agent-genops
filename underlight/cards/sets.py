"""Whole sets of settings a person keeps and lays down again: everything but the words, the pictures and the seed."""
from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Trouble, near, operation, places, sheets, texts
from ..models import bundle, missing
from . import batch, holding, shelf, wearing
from .dials import SIZE, as_number, whole

LAST = "last"
_FROM_THE_START = (
    {"id": "s-ideas", "name": "", "model": "", "settings": {"quality": "draft", "variety": 80}},
    {"id": "s-poster", "name": "", "model": "", "settings": {"shape": "tall", "quality": "hd"}},
    {"id": "s-wallpaper", "name": "", "model": "", "settings": {"shape": "16:9", "quality": "hd"}, "shapes": ["9:16", "16:9", "21:9"]},
)
"""Without a name of their own: they are called what the language of the reader has for them, until somebody renames them."""
_RATIOS = ("1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9", "1:2", "2:1")
_SIZE = ("shape", "size", *SIZE)
_WORN = ("styles", "base")
_MOST_DRAFTS, _LONGEST_NAME = 32, 40
_lock = threading.Lock()
Set = dict[str, Any]


@operation()
def list_sets(call: Call) -> Answer:
    """The sets of settings the person keeps. make(settings={"set": name}) lays one down."""
    return Answer({"sets": [_told(call, one) for one in _all(call)]})


@operation(writes=True, far=True)
def keep_set(
    call: Call,
    name: Annotated[str, "What the person calls it. One of that name is replaced. Empty: made of what it holds."] = "",
    model: Annotated[str, "Which model, from list_cards."] = "",
    settings: Annotated[dict[str, Any], "As make takes them. Empty: those of the sheet."] = {},
    sheet: Annotated[str, "Whose settings. Empty: the last one."] = "",
    before: Annotated[str, "The id of the set it is put before. Empty: at the end, or where the one of that name was."] = "",
) -> Answer:
    """Keep a whole set of settings, without words and seed, to be laid down again with one click or by its name."""
    model, own = _cleaned(model, settings) if settings or model else _of_sheet(call, sheet)
    with _lock:
        known, new = _all(call), {"id": f"s-{secrets.token_hex(3)}", "name": _name(name), "model": model, "settings": own}
        new["name"] = new["name"] or _made_up(call, new, known)
        if back := next((one for one in _FROM_THE_START if (one["model"], one["settings"]) == (model, own) and all(other["id"] != one["id"] for other in known)), None):
            new = {**back, "name": "" if _called(new["name"], [back]) else new["name"]}
        old = _called(new["name"] or name, known)
        new["id"] = old["id"] if old else new["id"]
        lying = [new if one is old else one for one in known] if old else [*known, new]
        _write(call, _placed(lying, new, before))
    return Answer({"set": _told(call, new)})


@operation(doors=("page",), writes=True, far=True)
def change_set(
    call: Call,
    id: Annotated[str, "Which set."],
    name: Annotated[str, "Its new name. Empty: it keeps the one it has."] = "",
    before: Annotated[str, "The id of the set it is put before, or last. Empty: it stays where it is."] = "",
) -> Answer:
    """Give a set another name or another place."""
    with _lock:
        known = _all(call)
        old = _found(call, id, known)
        new = {**old, "name": _name(name) or old["name"]}
        if (other := _called(new["name"], known)) and other is not old:
            raise Trouble("set_name_taken", name=new["name"])
        _write(call, _placed([new if one is old else one for one in known], new, before))
    return Answer({"set": _told(call, new)})


@operation(doors=("page",), writes=True, far=True)
def forget_set(call: Call, id: Annotated[str, "Which set."]) -> Answer:
    """Put a set away. The answer holds what keep_set takes to bring it back."""
    with _lock:
        known = _all(call)
        old = _found(call, id, known)
        after = known[known.index(old) + 1 :]
        _write(call, [one for one in known if one is not old])
    return Answer({"set": _told(call, old), "again": {"name": _name_of(call, old), "model": old["model"], "settings": old["settings"], "before": after[0]["id"] if after else ""}})


def laid(call: Call, given: dict[str, Any]) -> dict[str, Any]:
    """The same wish with the set it names spelled out. What was said beside it goes on top, and all of it counts as asked for by the person."""
    if "set" not in given["settings"]:
        return given
    said = {name: value for name, value in given["settings"].items() if name != "set"}
    if not (wanted := str(given["settings"]["set"] or "").strip()):
        return {**given, "settings": said}
    if given.get("card") not in (None, "", batch.CARD, batch.WALL):
        raise Trouble("not_a_choice", argument="card", given=given["card"], choices=batch.CARD)
    its = _found(call, wanted, _all(call))
    model, own = its["model"], dict(its["settings"])
    if given.get("model") and model and given["model"] != model:
        own = _for_any_model(model, own)
    if {*_SIZE} & {*said}:
        own = {name: value for name, value in own.items() if name not in _SIZE}
    taken_off = {"styles": [], "base": ""} if model and not given.get("model") else {}
    theirs = [*own, *(["model"] if model and not given.get("model") else [])]
    return {
        **given, "card": batch.CARD, "model": given.get("model") or model, "settings": {**taken_off, **own, **said}, "asked_for": [*dict.fromkeys([*given.get("asked_for", ()), *theirs])],
    }


def line(call: Call) -> str:
    """The sets by name, for an AI that is about to draw."""
    known = [f"{_name_of(call, one)} ({', '.join(_holds(call, one))})" for one in _all(call)]
    return f'{", ".join(known)}. Asked for one of them: settings={{"set": name}}' if known else ""


def _cleaned(model: str, settings: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    """Without words, pictures and seed, and with a value for every dial of the model, so that the set says it all."""
    card = shelf.card(batch.CARD)
    of_batch = {name: _of_batch(name, value, settings) for name, value in settings.items() if name in batch.USUAL and value not in (None, "")}
    own = {name: value for name, value in settings.items() if name not in (*batch.NAMES, "set", "seed") and not _is_words(card, name)}
    if not model:
        if lonely := [name for name in own if name != "shape"]:
            raise Trouble("argument_missing", operation="keep_set", argument=f"model ({', '.join(lonely)})")
        if own and own["shape"] not in _shapes(card.choices[0]):
            raise Trouble("not_a_choice", argument="shape", given=own["shape"], choices=", ".join(_shapes(card.choices[0])))
        return "", {**own, **of_batch}
    fitted = card.settings(own, card.choice(model))
    kept = {name: value for name, value in fitted.items() if name != "seed" and not _is_words(card, name) and (name in _WORN or name not in wearing.NAMES)}
    return card.choice(model).id, {**kept, **of_batch}


def _of_batch(name: str, value: Any, settings: Mapping[str, Any]) -> Any:
    if name == "count" and settings.get("quality") == "draft":
        return int(min(max(as_number(name, value), 1), _MOST_DRAFTS))
    return batch.fitted(name, value)


def _is_words(card: shelf.Card, name: str) -> bool:
    return name in card.takes or any(control.id == name and control.kind == "words" for control in card.controls)


def _of_sheet(call: Call, sheet: str) -> tuple[str, dict[str, Any]]:
    paper, card = sheets.read(call, sheet), shelf.card(batch.CARD)
    top = paper.version() if paper.now else None
    if top and top.card == batch.WALL:
        choice = next((one for one in card.choices if one.id == top.choice), card.choices[0])
        count = {"count": len(top.pieces)} if len(top.pieces) not in (0, batch.DRAFTS) else {}
        shape = _shape_like(choice, top.settings)
        return _cleaned(choice.id, {**({"shape": shape} if shape else {}), **{name: top.settings[name] for name in _WORN if top.settings.get(name)}, "quality": "draft", **count})
    drew = holding.before(paper, card, as_drawn=True)
    if drew is None:
        raise Trouble("nothing_to_vary", sheet=paper.title)
    return _cleaned(drew.choice.id, {**{name: value for name, value in drew.drew.items() if name in wearing.NAMES or card.has(name, drew.choice)}, **{name: value for name, value in drew.version.batch.items() if name in batch.USUAL}})


def _shapes(choice: shelf.Choice) -> dict[str, dict[str, Any]]:
    return next((control.options for control in shelf.card(batch.CARD).presets(choice) if control.id == "shape"), {})


def _shape_like(choice: shelf.Choice, size: Mapping[str, Any]) -> str:
    """The shape of this model that a small size stands for."""
    if not all(size.get(side) for side in SIZE):
        return ""
    wanted = size["width"] / size["height"]
    name, away = min(((name, abs(its["width"] / its["height"] / wanted - 1)) for name, its in _shapes(choice).items()), key=lambda one: one[1])
    return name if away < 0.05 else ""


def _for_any_model(model: str, own: Mapping[str, Any]) -> dict[str, Any]:
    """What means the same to another model: how many, how good, how far apart, and the shape."""
    choice = shelf.card(batch.CARD).choice(model)
    shape = shelf.card(batch.CARD).standing(own, choice).get("shape") or _shape_like(choice, own)
    return {**({"shape": shape} if shape else {}), **{name: value for name, value in own.items() if name in batch.USUAL}}


def _told(call: Call, one: Set) -> dict[str, Any]:
    return {"id": one["id"], "name": _name_of(call, one), "model": one["model"], "settings": one["settings"], **({"shapes": [{"shape": shape, "name": call.say(f"cards.sets.for.{shape}")} for shape in one["shapes"]]} if "shapes" in one else {}), "holds": _holds(call, one), "lacks": _lacks(call, one)}


def _holds(call: Call, one: Set) -> list[str]:
    """Four short words at most, first the shape and what differs from what one gets without a word."""
    card, own = shelf.card(batch.CARD), one["settings"]
    choice = next((choice for choice in card.choices if choice.id == one["model"]), None)
    tested = card.tested(choice) if choice else {}
    quality = own.get("quality", batch.USUAL["quality"])
    first, then = [], []

    def says(text: str, differs: bool) -> None:
        (first if differs else then).append(text)

    says(call.say(f"cards.batch.quality.{quality}"), quality != batch.USUAL["quality"])
    if "count" in own:
        says(call.say("cards.sets.count", count=own["count"]), own["count"] != batch.USUAL["count"])
    elif quality == "draft":
        says(call.say("cards.sets.count", count=batch.DRAFTS), True)
    size = _shapes(choice or card.choices[0]).get(own.get("shape", ""), own)
    if all(size.get(side) for side in SIZE):
        says(" / ".join(one.get("shapes", [_ratio(size)])), True)
    for style in own.get("styles") or ():
        named, _ = wearing.known(call, style["name"])
        says(f"{named} {whole(style['strength'])}" if "strength" in style else named, True)
    if own.get("base"):
        says(Path(own["base"].replace("\\", "/")).stem, True)
    if own.get("variety", batch.USUAL["variety"]) != batch.USUAL["variety"]:
        says(f"{call.say('cards.batch.variety')} {own['variety']}", True)
    for name, value in tested.items():
        if name not in SIZE and own.get(name, value) != value:
            says(f"{shelf.dial_name(call, card, name)} {own[name]}", True)
    if choice:
        then.insert(0, bundle(choice.model)["name"])
    return [*first, *then][:4]


def _ratio(size: Mapping[str, Any]) -> str:
    wide = size["width"] / size["height"]

    def away(ratio: str) -> float:
        left, right = map(int, ratio.split(":"))
        return abs(wide / (left / right) - 1)

    nearest = min(_RATIOS, key=away)
    return nearest if away(nearest) < 0.04 else f"{size['width']} x {size['height']}"


def _lacks(call: Call, one: Set) -> list[str]:
    choice = next((choice for choice in shelf.card(batch.CARD).choices if choice.id == one["model"]), None)
    gone = [choice.model] if choice and choice.loads(missing(call, choice.model)) else [one["model"]] if one["model"] and not choice else []
    base = one["settings"].get("base")
    return [*gone, *([base] if base and not wearing.is_here(call, "base", base) else []), *(style["name"] for style in one["settings"].get("styles") or () if not wearing.is_here(call, "style", style["name"]))]


def _all(call: Call) -> list[Set]:
    try:
        kept = places.read(_file(call))
        known = [*kept["sets"]]
        for before, one in zip(_FROM_THE_START, _FROM_THE_START[1:]):
            if one["id"] not in kept.get("offered", ("s-ideas", "s-poster")) and not any(_called(name, known) for name in _names(one)):
                beside = next((number for number, other in enumerate(known, 1) if other["id"] == before["id"]), len(known))
                known.insert(beside, dict(one))
        return known
    except (FileNotFoundError, ValueError):
        return [dict(one) for one in _FROM_THE_START]


def _write(call: Call, known: Iterable[Set]) -> None:
    places.write(_file(call), json.dumps({"sets": [*known], "offered": [one["id"] for one in _FROM_THE_START]}, ensure_ascii=False, indent=1))


def _file(call: Call) -> Path:
    return call.places.data / "sets.json"


def _placed(known: list[Set], one: Set, before: str) -> list[Set]:
    if not before or before == one["id"]:
        return known
    rest = [other for other in known if other is not one]
    place = next((number for number, other in enumerate(rest) if other["id"] == before), len(rest))
    return [*rest[:place], one, *rest[place:]]


def _found(call: Call, wanted: str, known: list[Set]) -> Set:
    found = next((one for one in known if one["id"] == wanted), None) or _called(wanted, known)
    if found is None:
        names = {_name_of(call, one): one for one in known}
        raise Trouble("unknown_set", given=wanted, nearest=", ".join(near(wanted, names) or names) or "-")
    return found


def _called(name: str, known: list[Set]) -> Set | None:
    """A person and their AI may speak two languages, so one that is there from the start is known by its name in each."""
    wanted = _name(name).casefold()
    return next((one for one in known if wanted and wanted in {its.casefold() for its in _names(one)}), None)


def _names(one: Set) -> list[str]:
    return [one["name"]] if one["name"] else [texts.say(language, f"cards.sets.{one['id']}") for language in texts.LANGUAGES]


def _name_of(call: Call, one: Set) -> str:
    return one["name"] or call.say(f"cards.sets.{one['id']}")


def _name(said: str) -> str:
    return " ".join(said.split())[:_LONGEST_NAME].strip()


def _made_up(call: Call, one: Set, known: list[Set]) -> str:
    name = _name(" ".join(_holds(call, one)[:2]))
    free = (f"{name} {number}" if number > 1 else name for number in range(1, len(known) + 2))
    return next(each for each in free if not _called(each, known))
