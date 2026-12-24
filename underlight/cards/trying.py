"""Several values of one setting side by side, and going on with one of them."""
from __future__ import annotations

import secrets
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, path_of, sheets
from ..models import missing
from . import bringing, draft_wall, drawing, holding, laying, shelf, takes, timing, wearing
from .dials import with_facts

MOST = 5
_SHEET = "Empty means the sheet last worked on."


@dataclass(frozen=True)
class Ground:
    """What stays the same in all of them."""

    paper: sheets.Sheet
    card: shelf.Card
    before: holding.Before
    thing: takes.Taken
    brought: tuple[bringing.Brought, ...] = ()

    def laid(self, call: Call, facts: dict[str, Any]) -> laying.Laid:
        choice = self.before.choice
        settings = self.card.settings(with_facts(self.before.settings, facts), choice, self.card.known(call, choice), [self.before.settings])
        return laying.lay(call, self.card, choice, self.before.words(choice), settings, self.thing)


@operation(writes=True, draws=True)
def try_values(
    call: Call,
    setting: Annotated[str, "One dial, preset or seed of the card, or strength for that of a style."],
    values: Annotated[list[str], "Two to five numbers or names. Empty takes five worth seeing."] = [],
    sheet: Annotated[str, _SHEET] = "",
    style: Annotated[str, "Which style, when the picture wears several."] = "",
) -> Answer:
    """Draw the picture on a sheet up to five times at once, with the same words and seed and another value of one setting each. When the person has chosen, pick_one goes on with it."""
    return several(call, ground(call, sheet), setting, values, style)


def several(call: Call, ground: Ground, setting: str, values: list[Any] = [], style: str = "") -> Answer:
    card, choice, before = ground.card, ground.before.choice, ground.before
    if choice.model and missing(call, choice.model):
        raise Trouble("model_missing_here", Repair("get_ready", {"model": choice.model}), model=call.say(f"card.{card.id}.model.{choice.id}"))
    card.ready(call, choice)
    facts = _facts(call, ground, setting, values, style)
    laid = [ground.laid(call, fact) for fact in facts]
    graph, saves = side_by_side([one.graph for one in laid])
    shown = ground.laid(call, {})
    if shown.document:
        shown.document["extra"]["underlight"]["tried"] = facts
    version = sheets.add(
        call, ground.paper.id, card=card.id, choice=choice.id, idea=before.idea, prompt=before.words(choice), added="" if "idea" in before.turned else before.version.added, **before.written,
        settings={**ground.thing.kept, **before.settings}, touched=_held(before), source=ground.thing.source, begun_with=before.turned,
    )
    seconds = timing.expected(call, card, choice, *(with_facts(before.settings, fact) for fact in facts))
    more = [] if values or not (dial := choice.dial(setting)) else [value for value in dial.tried if value not in {fact.get(setting) for fact in facts}]
    jobs.start(call, graph, ground.paper.id, version.id, seconds, shown.of(ground.paper.id, version), facts, saves)
    told = {"sheet": ground.paper.id, "version": version.id, "values": {str(number): plainly(fact) for number, fact in enumerate(facts, 1)}, **({"not_shown": more} if more else {}), **({"expected_seconds": seconds} if seconds else {}), **bringing.told(call, card, _brought(ground, setting, values))}
    return Answer(told, Next("wait", {"id": ground.paper.id}, call.say("cards.next.wait")))


@operation(writes=True, draws=True)
def pick_one(
    call: Call,
    number: Annotated[int, "Its number, counted from 1."],
    sheet: Annotated[str, _SHEET] = "",
    version: Annotated[str, "The version that holds the pictures. Empty takes the newest one with several."] = "",
    prompt: Annotated[str, "Only when the person wants it otherwise, for example at night: all its words anew, with that changed."] = "",
    denoise: Annotated[float, "How far a draft goes when it is drawn large: 0.5 keeps every shape, 0.8 lets the scene change. 0 takes what suits."] = 0,
    written_by: Annotated[str, "Your name, with a prompt."] = "",
) -> Answer:
    """Go on with one of several pictures. A small draft of a wall is drawn large, as the next version. One of several values lies on top as it is, and the person holds its value."""
    paper = sheets.read(call, sheet)
    many = paper.version(version) if version else next((one for one in reversed(paper.versions) if sheets.tried(one) or _is_posters(one)), None)
    if many is None:
        raise Trouble("nothing_to_pick", Repair("try_values", {"sheet": paper.id, "setting": "seed"}), sheet=paper.title)
    pictures = [one for one in many.pieces if one.kind == "picture"]
    if number < 1:
        raise Trouble("unknown_picture", sheet=paper.title, given=number, count=len(pictures))
    if _is_posters(many):
        return drawing.make(call, many.idea, card=many.card, sheet=paper.id, settings={"poster": {"pick": number, "version": many.id, **({"words": prompt} if prompt else {})}})
    path_of(call, paper.id, many.id, number)
    if many.card == draft_wall.CARD:
        return draft_wall.large(call, paper, many, number, prompt, denoise, written_by)
    piece = pictures[number - 1]
    facts = {name: value for name, value in piece.facts.items() if isinstance(value, (int, float, str))}
    card = shelf.card(many.card)
    choice = card.choice(many.choice)
    settings = with_facts({**card.tested(choice), **card.spelled_out(many.settings, choice)}, facts)
    chosen = holding.names(card, choice, [name for name in facts if name not in ("style", "prompt")])
    now = holding.before(paper, card, as_drawn=True)
    held = holding.names(card, choice, [*(now.held if now else many.touched), *(name for name in chosen if name != "seed")])
    words = str(facts.get("prompt", many.prompt))
    taken = takes.take(call, card.takes, paper, settings)
    laid = laying.lay(call, card, choice, words, _fitted(call, card, choice, settings, settings), taken)
    idea = card.titled(call, many.idea, settings)
    picked = sheets.add(
        call, paper.id, card=card.id, choice=choice.id, idea=idea, prompt=idea if words == many.idea else words, written_by=many.written_by, added=many.added, settings=settings,
        touched=tuple(name for name in held if name in settings or name == "model"), source=many.id, given_back=_set_since(call, card, choice, settings, now, chosen),
        state="done", picture=piece.file, pieces=(sheets.Piece(piece.file, piece.kind),), **_measured(call, piece.file),
        begun_with={name: its for name, its in many.turned.items() if name in facts},
    )
    jobs.keep(call, laid.graph, paper.id, picked.id, timing.expected(call, card, choice, settings), laid.of(paper.id, picked))
    if prompt:
        return drawing.draw(call, {"idea": many.idea, "prompt": prompt, "sheet": paper.id, "card": card.id, "written_by": written_by})
    return Answer({"sheet": paper.id, "version": picked.id, "settings": sheets.settings_of(picked)}, Next("make", {"sheet": paper.id}, call.say("cards.next.go_on")))


def _is_posters(version: sheets.Version) -> bool:
    """The same words set in several ways."""
    poster = version.settings.get("poster")
    return isinstance(poster, dict) and len(poster.get("shown") or ()) > 1


def _fitted(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], drawn: dict[str, Any]) -> dict[str, Any]:
    return card.settings({name: value for name, value in settings.items() if name not in card.takes}, choice, card.known(call, choice), [drawn])


def _set_since(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], now: holding.Before | None, chosen: Iterable[str]) -> dict[str, Any]:
    """What the person set while the pictures lay there. The picked one was drawn without it, the next one has it."""
    if now is None:
        return {}
    kept = holding.carried(now, card, choice, True)
    since = {name: value for name, value in kept.items() if name not in chosen and name in now.held}
    then = _fitted(call, card, choice, {**settings, **since}, now.settings)
    return {name: then.get(name) for name in since if then.get(name) != settings.get(name)}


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
    ends = [name for name in first if name not in fed]
    # A graph of somebody else may also show pictures on the way, and go on behind the part that saves.
    saving = next((name for name in [*ends, *first] if "filename_prefix" in first[name]["inputs"]), ends[0])
    return whole, tuple(f"{saving}_{number}" for number in range(1, len(graphs) + 1))


def plainly(facts: dict[str, Any]) -> Any:
    return next(iter(facts.values())) if len(facts) == 1 or "style" in facts else " x ".join(map(str, facts.values()))


def ground(call: Call, sheet: str) -> Ground:
    paper = sheets.read(call, sheet)
    top = paper.version() if paper.now else None
    before = holding.before(paper, shelf.card(top.card)) if top and top.card in shelf.cards() else None
    if before is None:
        raise Trouble("nothing_to_vary", sheet=paper.title)
    card = shelf.card(before.version.card)
    if shelf.is_wall(before.version):
        raise Trouble("one_of_them_first", Repair("pick_one", {"sheet": paper.id, "number": 1}), sheet=paper.title)
    # five are drawn from values that can be drawn here, and each piece says the one it was drawn with
    settings, brought = bringing.settled(card, before.choice, before.settings, card.known(call, before.choice), [before.settings])
    before = replace(before, settings={**before.settings, **{name: value for name, value in settings.items() if name in before.settings}})
    return Ground(paper, card, before, takes.take(call, card.takes, paper, before.drew), tuple(brought))


def _brought(ground: Ground, setting: str, values: Any) -> list[bringing.Brought]:
    """What is the same in all of them and did not stand on the sheet like this, and each number that was asked for and lies outside."""
    card, choice = ground.card, ground.before.choice
    dial, asked = choice.dial(setting) or card.own_dial(setting), values if isinstance(values, list) else [values]
    own = [one for value in asked for one in bringing.between(card, choice, {setting: value}, {setting: dial.fitted(value)})] if dial and dial.is_number else []
    return [*(one for one in ground.brought if one.name != setting), *own]


def _held(before: holding.Before) -> tuple[str, ...]:
    return tuple(name for name in before.held if name in before.settings or name == "model")


def _facts(call: Call, ground: Ground, setting: str, values: list[Any], style: str) -> list[dict[str, Any]]:
    """For each picture what sets it apart."""
    card, choice, before = ground.card, ground.before.choice, ground.before
    wanted = values if isinstance(values, list) else [values]
    setting = "shape" if setting == "size" and not any(control.id == "size" for control in card.own_controls(choice)) else setting
    dial = choice.dial(setting) or card.own_dial(setting)
    preset = next((control for control in card.presets(choice) if control.id == setting), None)
    own = next((control for control in card.own_controls(choice) if control.id == setting and control.kind == "choice"), None)
    if setting == "seed" and "seed" in before.drew:
        facts = [{"seed": value} for value in wanted or [secrets.randbelow(2**48) for _ in range(MOST)]]
    elif setting in ("strength", "styles") and not dial and (choice.writing or before.settings.get("styles")):
        worn = [one for one in before.settings.get("styles") or [] if "strength" in one]
        named = [one for one in worn if one["name"] == style] or [one for one in worn if style.lower() in str(one["name"]).lower()]
        if len(named) != 1:
            raise Trouble("strength_of_which", count=len(worn))
        name, now = named[0]["name"], named[0]["strength"]
        facts = [{"strength": wearing.STRENGTH.fitted(value), "style": name} for value in wanted or choice.strength.spread(wearing.known(call, name)[1], now)]
    elif preset:
        facts = [card.spelled_out({setting: value}, choice) for value in wanted or preset.options]
    elif dial and setting not in shelf.SIZE:
        known = card.known(call, choice).get(setting, ())
        facts = [{setting: dial.fitted(value, known)} for value in wanted or dial.spread(card.settings({}, choice)[setting], before.settings.get(setting))]
    elif own:
        facts = [{setting: card.settings({setting: value}, choice)[setting]} for value in wanted or [*own.options][:MOST]]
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
