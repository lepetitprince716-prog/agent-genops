"""Several values of one setting side by side, and going on with one of them."""
from __future__ import annotations

import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, sheets
from ..hub.pictures import path_of
from ..models import missing
from . import drawing, holding, laying, shelf, takes, timing

MOST = 5
_STRENGTHS = (0.0, 0.3, 0.6, 0.9, 1.2)
_SHEET = "Empty means the sheet last worked on."


@dataclass(frozen=True)
class Ground:
    """What stays the same in all of them."""

    paper: sheets.Sheet
    card: shelf.Card
    before: holding.Before
    thing: takes.Taken

    def laid(self, call: Call, facts: dict[str, Any]) -> laying.Laid:
        choice = self.before.choice
        settings = self.card.settings(with_facts(self.before.settings, facts), choice, self.card.known(call, choice))
        return laying.lay(call, self.card, choice, self.before.version.prompt, settings, self.thing)


@operation(writes=True)
def try_values(
    call: Call,
    setting: Annotated[str, "One dial, preset or seed of the card, or strength for that of a style."],
    values: Annotated[list[str], "Two to five numbers or names. Empty takes five worth seeing."] = [],
    sheet: Annotated[str, _SHEET] = "",
    style: Annotated[str, "Which style, when the picture wears several."] = "",
) -> Answer:
    """Draw the picture on a sheet up to five times at once, with the same words and seed and another value of one setting each. When the person has chosen, pick_one goes on with it."""
    ground = _ground(call, sheet)
    card, choice, before = ground.card, ground.before.choice, ground.before
    if choice.model and missing(call, choice.model):
        raise Trouble("model_missing_here", Repair("get_ready", {"model": choice.model}), model=call.say(f"card.{card.id}.model.{choice.id}"))
    facts = _facts(call, ground, setting, values, style)
    laid = [ground.laid(call, fact) for fact in facts]
    graph, saves = side_by_side([one.graph for one in laid])
    shown = ground.laid(call, {})
    shown.document["extra"]["underlight"]["tried"] = facts
    version = sheets.add(
        call, ground.paper.id, card=card.id, choice=choice.id, idea=before.version.idea, prompt=before.version.prompt, written_by=before.version.written_by, added=before.version.added,
        settings={**ground.thing.kept, **before.settings}, touched=_held(before), source=ground.thing.source,
    )
    seconds = timing.expected(call, card, choice, before.settings, len(facts))
    jobs.start(call, graph, ground.paper.id, version.id, seconds, shown.of(ground.paper.id, version.id), facts, saves)
    told = {"sheet": ground.paper.id, "version": version.id, "values": {str(number): plainly(fact) for number, fact in enumerate(facts, 1)}, **({"expected_seconds": seconds} if seconds else {})}
    return Answer(told, Next("wait", {"id": ground.paper.id}, call.say("cards.next.wait")))


@operation(writes=True)
def pick_one(
    call: Call,
    number: Annotated[int, "Its number, counted from 1."],
    sheet: Annotated[str, _SHEET] = "",
    version: Annotated[str, "The version that holds the pictures. Empty takes the newest one with several."] = "",
) -> Answer:
    """Go on with one of several pictures: it lies on top as a version of its own, and the person holds its value. Nothing is drawn again."""
    paper = sheets.read(call, sheet)
    many = paper.version(version) if version else next((one for one in reversed(paper.versions) if sheets.tried(one)), None)
    if many is None:
        raise Trouble("nothing_to_pick", Repair("try_values", {"sheet": paper.id, "setting": "seed"}), sheet=paper.title)
    path_of(call, paper.id, many.id, number)
    piece = [one for one in many.pieces if one.kind == "picture"][number - 1]
    facts = {name: value for name, value in piece.facts.items() if isinstance(value, (int, float, str))}
    card = shelf.card(many.card)
    choice = card.choice(many.choice)
    settings = with_facts({**card.tested(choice), **card.spelled_out(many.settings, choice)}, facts)
    held = holding.names(card, choice, [*many.touched, *(name for name in facts if name not in ("seed", "style", "prompt"))])
    prompt = str(facts.get("prompt", many.prompt))
    taken = takes.take(call, card.takes, paper, settings)
    laid = laying.lay(call, card, choice, prompt, card.settings({name: value for name, value in settings.items() if name not in card.takes}, choice, card.known(call, choice)), taken)
    picked = sheets.add(
        call, paper.id, card=card.id, choice=choice.id, idea=many.idea, prompt=prompt, written_by=many.written_by, added=many.added, settings=settings,
        touched=tuple(name for name in held if name in settings or name == "model"), source=many.id,
        state="done", picture=piece.file, pieces=(sheets.Piece(piece.file, piece.kind),), **_measured(call, piece.file),
    )
    jobs.keep(call, laid.graph, paper.id, picked.id, timing.expected(call, card, choice, settings), laid.of(paper.id, picked.id))
    return Answer({"sheet": paper.id, "version": picked.id, "settings": sheets.settings_of(picked)}, Next("make", {"sheet": paper.id}, call.say("cards.next.go_on")))


def with_facts(settings: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    """The settings one of several pictures was drawn with."""
    changed = {name: value for name, value in facts.items() if name in settings}
    if "strength" in facts and "strength" not in settings:
        changed["styles"] = [{**style, "strength": facts["strength"]} if style["name"] == facts.get("style", style["name"]) else style for style in settings.get("styles", [])]
    return {**settings, **changed}


def side_by_side(graphs: list[dict[str, Any]]) -> tuple[dict[str, Any], tuple[str, ...]]:
    """One graph that does the work of several. What is the same in all of them is there once, and so is what it hangs on; the rest is there for each.
    Also the node that saves, one for each graph."""
    first = graphs[0]
    alike: dict[str, bool] = {}

    def is_alike(name: str) -> bool:
        if name not in alike:
            alike[name] = all(graph.get(name, {}).get("inputs") == first[name]["inputs"] for graph in graphs) and all(is_alike(source) for source in _sources(first[name], first))
        return alike[name]

    fed = {source for node in first.values() for source in _sources(node, first)}
    shared = {name for name in first if name in fed and is_alike(name)}
    whole = {name: first[name] for name in first if name in shared}
    for number, graph in enumerate(graphs, 1):
        for name, node in graph.items():
            if name not in shared:
                inputs = {port: [f"{value[0]}_{number}", value[1]] if _is_link(value, graph) and value[0] not in shared else value for port, value in node["inputs"].items()}
                whole[f"{name}_{number}"] = {**node, "inputs": inputs}
    saving = next(name for name in first if name not in fed)
    return whole, tuple(f"{saving}_{number}" for number in range(1, len(graphs) + 1))


def plainly(facts: dict[str, Any]) -> Any:
    return next(iter(facts.values())) if len(facts) == 1 or "style" in facts else " x ".join(map(str, facts.values()))


def _ground(call: Call, sheet: str) -> Ground:
    paper = sheets.read(call, sheet)
    top = paper.version() if paper.now else None
    before = holding.before(paper, shelf.card(top.card)) if top and top.card in shelf.cards() else None
    if before is None:
        raise Trouble("nothing_to_vary", sheet=paper.title)
    card = shelf.card(before.version.card)
    return Ground(paper, card, before, takes.take(call, card.takes, paper, before.drew))


def _held(before: holding.Before) -> tuple[str, ...]:
    return tuple(name for name in before.held if name in before.settings or name == "model")


def _facts(call: Call, ground: Ground, setting: str, values: list[Any], style: str) -> list[dict[str, Any]]:
    """For each picture what sets it apart."""
    card, choice, before = ground.card, ground.before.choice, ground.before
    wanted = values if isinstance(values, list) else [values]
    dial = choice.dial(setting) or card.own_dial(setting)
    preset = next((control for control in card.presets(choice) if control.id == setting), None)
    if setting == "seed" and "seed" in before.drew:
        facts = [{"seed": value} for value in wanted or [secrets.randbelow(2**48) for _ in range(MOST)]]
    elif setting in ("strength", "styles") and not dial:
        worn = [one for one in before.settings.get("styles") or [] if "strength" in one]
        named = [one for one in worn if style.lower() in str(one["name"]).lower()]
        if len(named) != 1:
            raise Trouble("strength_of_which", count=len(worn))
        facts = [{"strength": round(shelf.dials.as_number("strength", value), 2), "style": named[0]["name"]} for value in wanted or _STRENGTHS]
    elif preset:
        facts = [card.spelled_out({setting: value}, choice) for value in wanted or preset.options]
    elif dial and setting not in shelf.SIZE:
        known = card.known(call, choice).get(setting, ())
        facts = [{setting: dial.fitted(value, known)} for value in wanted or dial.spread(card.settings({}, choice)[setting])]
    else:
        raise _elsewhere(call, ground, setting)
    if setting == "seed":
        facts = [{"seed": card.settings(fact, choice)["seed"]} for fact in facts]
    facts = [fact for number, fact in enumerate(facts) if fact not in facts[:number]]
    if not 2 <= len(facts) <= MOST:
        raise Trouble("too_many_values" if len(facts) > MOST else "one_value_only", setting=holding.name_of(call, card, setting), most=MOST)
    return facts


def _elsewhere(call: Call, ground: Ground, setting: str) -> Trouble:
    card, choice = ground.card, ground.before.choice
    names = [*(dial.id for dial in choice.dials if dial.id not in shelf.SIZE), *(control.id for control in card.own_controls() if control.kind == "number"), *(control.id for control in card.presets(choice))]
    if setting in shelf.SIZE:
        return Trouble("unknown_setting", card=card.id, given=setting, nearest="shape")
    try:
        card.settings({setting: None}, choice)
    except Trouble as trouble:
        if trouble.code == "dial_not_here":
            its = ground.before.version
            return drawing.with_another_model(call, card, {"idea": its.idea, "card": card.id, "sheet": ground.paper.id}, trouble)
    return Trouble("unknown_setting", card=card.id, given=setting, nearest=", ".join(names))


def _measured(call: Call, file: str) -> dict[str, int]:
    from PIL import Image

    try:
        with Image.open(call.places.output / file) as image:
            return {"width": image.width, "height": image.height}
    except OSError:
        return {}


def _sources(node: dict[str, Any], graph: dict[str, Any]) -> Iterable[str]:
    return [value[0] for value in node["inputs"].values() if _is_link(value, graph)]


def _is_link(value: Any, graph: dict[str, Any]) -> bool:
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str) and value[0] in graph
