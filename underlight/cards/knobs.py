"""What can be turned on the sheet in front, in one description for the page and for ComfyUI's editor."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Annotated, Any

from ..hub import Answer, Call, operation, sheets
from ..models import missing, size_to_fetch
from . import batch, bringing, drawing, high_definition, holding, shelf, timing, trying, turning, wearing
from .dials import SIZE, Dial


@operation(doors=("page",))
def knobs_of(
    call: Call,
    sheet: Annotated[str, "Which sheet. Empty: one that nothing was drawn on yet."] = "",
    card: Annotated[str, "Whose values. Empty: the card that drew last."] = "",
    model: Annotated[str, "Empty: the one that would draw next."] = "",
    settings: Annotated[dict[str, Any], "What a page holds for a sheet that nothing was drawn on yet."] = {},
) -> Answer:
    """What can be turned here, in the order it is shown, and how long a picture takes."""
    paper = sheets.read(call, sheet) if sheet else None
    its = shelf.card(card or holding.card_of(paper, False))
    before = holding.before(paper, its)
    choice = its.choice(model) if model else drawing.chosen_for(call, its, {"model": "", "prompt": before.prompt if before else "", "idea": before.idea if before else ""}, before)
    # a style that was turned on together with another model is not one of the model before
    kept = {**holding.carried(before, its, choice, True), **{name: change["to"] for name, change in before.turned.items() if name in wearing.NAMES}} if before else {}
    wish, settings = batch.apart(its, settings)
    here = its.known(call, choice)
    known = {name: [*listed, kept[name]] if isinstance(kept.get(name), str) and kept[name] not in listed else listed for name, listed in here.items()}
    held = {name: value for name, value in drawing.for_another(its, choice, {"settings": settings})["settings"].items() if name not in its.takes}
    settings, brought = bringing.settled(its, choice, {**kept, **held}, here, [kept])
    taken, places = its.knobs(call)
    writes = [{"id": control.id, "name": call.say(f"card.{its.id}.{control.id}"), **({"above": dict([control.above])} if control.above else {})} for control in its.own_controls(choice) if control.kind == "words"]
    single = _in_order(call, its, choice, settings, known)
    beside = {one.name: {"was": one.was, "now": one.now, "say": one.line(call), **({"lacks": call.say("cards.not_here", given=bringing.short(one.was[one.name]))} if one.why == "lacks" else {})} for one in brought}
    beside |= {name: {"was": {name: settings[name]}, "now": {name: settings[name]}, "say": why} for name, why in bringing.past_the_ends(call, its, choice, settings).items()}
    single = [{**knob, "brought": beside[knob["id"]]} if knob["id"] in beside else knob for knob in single]
    if taken:
        single = [{**knob, "usual": True} if knob["kind"] == "switch" else knob for knob in single]  # nothing else of the card stands beside them
    return Answer({"knobs": [*taken, *single], **({"places": places} if places else {}), "writes": writes, "takes": _takes(call, its, choice, settings, _made_from(paper, before)), **_changed(call, paper, its, before, choice, settings), **({"batch": _batch(call, its, choice, settings, wish, before)} if batch.is_for(its) else {})})


def _batch(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], said: dict[str, Any], before: holding.Before | None) -> dict[str, Any]:
    """How many, how far apart and how good, with what each costs."""
    turned = {name: its["to"] for name, its in batch.turned_on(before).items()}
    now = batch.resolved(call, {**turned, **said}, before.version if before else None)
    usual = batch.USUAL

    def named(of: str, ids: Iterable[str]) -> list[dict[str, Any]]:
        return [{"id": id, "name": call.say(f"cards.batch.{of}.{id}")} for id in ids]

    qualities = [{**one, **cost} for one in named("quality", batch.QUALITIES) if (cost := _costs(call, card, choice, settings, one["id"], now.count))]
    return {
        "count": {"name": call.say("cards.batch.count"), "now": now.count, "tested": usual["count"], "tried": [*batch.SHOWN]},
        "variety": {"name": call.say("cards.batch.variety"), "now": now.variety, "tested": usual["variety"], "low": 0, "high": 100, "step": 5, "ends": [call.say(f"cards.batch.variety.{end}") for end in ("low", "high")]},
        "quality": {"name": call.say("cards.batch.quality"), "now": now.quality, "tested": usual["quality"], "tried": qualities},
        "vary": {"name": call.say("cards.batch.vary"), "tried": named("vary", batch.HOW_FAR)},
    }


def _costs(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], quality: str, count: int) -> dict[str, Any]:
    """How many pictures of what size, in how many seconds, and what would have to be fetched. Nothing where this installation cannot do it."""
    if quality == "draft":
        wall = shelf.cards().get(batch.WALL)
        its = next((one for one in wall.choices if one.id == choice.id), None) if wall else None
        if its is None:
            return {}
        size = wall.settings(batch.small(card, choice, settings), its)
        seconds = timing.expected(call, wall, its, *[size] * batch.DRAFTS)
        return {"count": batch.DRAFTS, "size": {side: size[side] for side in SIZE}, **({"seconds": seconds} if seconds else {})}
    seconds = timing.expected(call, card, choice, *[settings] * count)
    if quality == "standard":
        return {"count": count, "size": {side: settings[side] for side in SIZE}, **({"seconds": seconds} if seconds else {})}
    if not high_definition.is_here():
        return {}
    larger = high_definition.enlarging(choice)
    more = high_definition.seconds(call, card, choice, settings, count)
    fetch = {"fetch": {"model": larger.model, "size": size_to_fetch(call, larger.model)}} if larger.loads(missing(call, larger.model)) else {}
    return {"count": count, "size": high_definition.size_of(choice, settings), **({"seconds": round(seconds + more, 1)} if seconds and more else {}), **fetch}


def _changed(call: Call, paper: sheets.Sheet | None, card: shelf.Card, before: holding.Before | None, choice: shelf.Choice, settings: dict[str, Any]) -> dict[str, Any]:
    """What a style or a model that was turned changes besides itself: the words the picture is really drawn with, and the styles that stay behind with their model."""
    if not paper or not before:
        return {}
    said = wearing.said(call, before.prompt, settings, paper.id)
    words = {"words": {"from": before.prompt, "to": said}} if before.prompt and said != before.prompt else {}
    if settings.get("styles") or "styles" in before.turned:
        return words
    under = next((version for version in paper.versions if version.id == before.version.source and version.card == card.id), None)
    left = next((version.settings["styles"] for version in (before.version, under) if version and version.choice != choice.id and version.settings.get("styles")), [])
    return {**words, **({"left": [wearing.known(call, worn["name"])[0] for worn in left]} if left else {})}


def _in_order(call: Call, card: shelf.Card, choice: shelf.Choice, settings: Mapping[str, Any], known: Mapping[str, Iterable[str]]) -> list[dict[str, Any]]:
    """Rulers first, those of the styles before all others, then the size and the lists. What lies outside is chosen in the order of the card."""
    tested = card.tested(choice)
    controls = card.own_controls(choice)
    styles = [_style(call, card, choice, worn) for worn in settings.get("styles") or () if "strength" in worn]
    sizes = [_size(call, card, choice, tested)] if choice.dial("width") else []
    own = [_control(call, card, choice, control) for control in controls if control.kind in ("number", "choice")]
    dials = [_dial(call, card, choice, dial, tested[dial.id], known) for dial in choice.dials if dial.id not in SIZE]
    inside = {dial.id for dial in choice.dials if dial.inside}
    first = [knob for knob in [*styles, *sizes, *own, *dials] if knob["id"] not in inside][: turning.OUTSIDE]
    rest = [_control(call, card, choice, control) for control in controls if control.kind == "switch"]
    rest += [_models(call, card, choice)] if len(card.choices) > 1 else []
    seed = [{"id": "seed", "kind": "seed", "name": shelf.dial_name(call, card, "seed")}] if any(control.kind == "seed" for control in controls) else []
    numbers, lists = ([knob for knob in [*own, *dials] if (knob["kind"] == "number") is wanted] for wanted in (True, False))
    return [{**knob, "usual": knob in first or knob in seed} for knob in [*styles, *numbers, *sizes, *lists, *rest, *seed]]


def _style(call: Call, card: shelf.Card, choice: shelf.Choice, worn: Mapping[str, Any]) -> dict[str, Any]:
    title, best = wearing.known(call, worn["name"])
    reach = choice.strength
    return {
        "id": "strength", "kind": "number", "name": "LoRA", "style": worn["name"], "title": title,
        "low": reach.low, "high": max(reach.high, best or 0), "step": reach.step, **({"tested": best} if best else {}), **shelf.ends(call, card, choice, "strength"),
    }


def _dial(call: Call, card: shelf.Card, choice: shelf.Choice, dial: Dial, tested: Any, known: Mapping[str, Iterable[str]]) -> dict[str, Any]:
    its = {"id": dial.id, "kind": "number" if dial.is_number else "choice", "name": shelf.dial_name(call, card, dial.id), "tested": tested}
    if dial.is_number:
        return {**its, "low": dial.low, "high": dial.high, "step": dial.step, **shelf.ends(call, card, choice, dial.id)}
    return {**its, "tried": [*dial.tried], "all": [*known[dial.id]]}


def _control(call: Call, card: shelf.Card, choice: shelf.Choice, control: shelf.Control) -> dict[str, Any]:
    its = {"id": control.id, "kind": control.kind, "name": call.say(f"card.{card.id}.{control.id}"), **({} if control.default is None else {"tested": control.default})}
    if control.kind == "number":
        return {**its, "low": control.low, "high": control.high, "step": control.step, **shelf.ends(call, card, choice, control.id)}
    if control.kind == "choice":
        return {**its, "tried": [*control.options], "all": [*control.options], "words": {option: call.say(f"card.{card.id}.{control.id}.{option}") for option in control.options}}
    return its


def _size(call: Call, card: shelf.Card, choice: shelf.Choice, tested: Mapping[str, Any]) -> dict[str, Any]:
    sides = {name: {"low": dial.low, "high": dial.high, "step": dial.step, "tested": tested[name]} for name in SIZE if (dial := choice.dial(name))}
    shapes = [
        {"id": option, "name": call.say(f"card.{card.id}.{control.id}.{option}"), **values}
        for control in card.presets(choice) for option, values in control.options.items() if values.keys() == {*SIZE}
    ]
    return {"id": "size", "kind": "size", "name": call.say("cards.dial.size"), **sides, "shapes": shapes}


def _models(call: Call, card: shelf.Card, choice: shelf.Choice) -> dict[str, Any]:
    names = {other.id: call.say(f"card.{card.id}.model.{other.id}") for other in card.choices}
    return {"id": "model", "kind": "choice", "name": call.say("cards.dial.model"), "tried": [*names], "all": [*names], "words": names}


def _made_from(paper: sheets.Sheet | None, before: holding.Before | None) -> tuple[int, int]:
    return timing.size_of_source(paper, before.version) if paper and before else (0, 0)


def _takes(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], size: tuple[int, int]) -> dict[str, Any]:
    if card.page:
        return {"quick": False, "at_once": False}  # another computer draws those
    each = [settings] * shelf.in_one_go(card, choice, settings)
    seconds = timing.expected(call, card, choice, *each, size=size)
    five = timing.expected(call, card, choice, *[settings] * trying.MOST, size=size) if card.gives == "picture" else 0
    quick = turning.is_quick(call, card, choice, settings, size)
    return {**({"seconds": seconds} if seconds else {}), **({"five": five} if five else {}), "quick": quick, "at_once": quick and turning.wants_at_once(call)}
