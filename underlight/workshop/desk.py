from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Annotated, Any

from ..cards import on_top, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, events, near, operation, places, sheets
from . import carried, changing, gist, making, needs, running, steps, work
from .own_card import FOLDER, OwnCard, look_again, plainly

_CARD = "The id of the card. Empty: the one made last."
_NAME = "card.{}.name"


@operation(offline=True)
def list_own_cards(call: Call) -> Answer:
    """The cards the person made themselves, and the workflow that was read last."""
    own = [card for card in shelf.cards().values() if isinstance(card, OwnCard)]
    return Answer({"own_cards": [{"id": card.id, "name": card.own["name"], "envelope": card.envelope, "takes": card.takes, "from": card.own.get("from", {}).get("title", "")} for card in own]})


@operation()
def read_workflow(
    call: Call,
    file: Annotated[str, "Full path of a workflow (.json), or of a picture or clip that carries one. Empty: the one read last."] = "",
    workflow: Annotated[str, "Its number, w-..., to read it once more."] = "",
) -> Answer:
    """Read a ComfyUI workflow somebody found: what it takes and gives, which models and packs it needs and which of them are here, and every setting. Nothing runs and nothing is installed."""
    found = work.read(call, carried.open_file(_found(call, file))) if file else work.again(call, workflow)
    if call.door == "page":
        return Answer(gist.facts(found))
    return Answer({"workflow": found.id, "gist": gist.told(found)}, Next("make_card", {"workflow": found.id, "name": "...", "outside": making_ids(found)}, call.say("workshop.next.choose")))


@operation(writes=True)
def make_card(
    call: Call,
    name: Annotated[str, "What the person calls it, in their language: a few words that say what it does."],
    workflow: Annotated[str, "Its number, w-... from read_workflow. Empty: the one read last."] = "",
    promise: Annotated[str, "One plain sentence in their language: what goes in and what comes out."] = "",
    outside: Annotated[list[str], "The settings people really turn, five at most, by their ids. Width and height count as one: size. Empty: the most telling ones."] = [],
    envelope: Annotated[str, "Where it lies: draw, line, colour, change, move, solid or use. Empty: by what it takes and gives."] = "",
    writing: Annotated[str, "Two or three lines for the AI that writes for it: how these words want to be written, from what the workflow shows."] = "",
) -> Answer:
    """Make a card of a workflow that was read. From then on it is used like any other card, with make."""
    found = work.again(call, workflow)
    id = free_id(name)
    card, graph = making.build(found, id, name.strip(), promise.strip(), envelope, outside, {})
    card["own"]["writing"] = _writing(found, writing)
    keep(call, id, card, graph)
    return _made(call, id, found)


@operation(writes=True)
def keep_steps(
    call: Call,
    name: Annotated[str, "What the person calls it, in their language: a few words that say what it does."],
    promise: Annotated[str, "One plain sentence in their language: what goes in and what comes out."] = "",
    sheet: Annotated[str, "Empty: the last one."] = "",
    version: Annotated[str, "The version it should lead to. Empty: the one on top."] = "",
    envelope: Annotated[str, "Where it lies: draw, line, colour, change, move, solid or use. Empty: where its last step lies."] = "",
) -> Answer:
    """Make a card of what was just done on a sheet: every step that led to the picture, with its settings. From then on one sentence, or one picture, runs them all again. What needs a hand each time, such as a marked place, is asked for at that step."""
    paper = sheets.read(call, sheet)
    done, brought = steps.taken_from(paper, version)
    if not done:
        raise Trouble("no_steps_yet", sheet=paper.title)
    last = shelf.card(done[-1]["card"])
    id = free_id(name)
    own = {"format": 1, "kind": "steps", "name": name.strip(), "promise": promise.strip(), "steps": [dict(step) for step in done]}
    keep(call, id, {"id": id, "envelope": envelope if envelope in shelf.ENVELOPES else last.envelope if len(done) == 1 or brought else "draw", "own": own})
    _show(call, id, paper, version, brought)
    card = shelf.card(id)
    told = {"card": id, "name": own["name"], "steps": [_step_said(call, step) for step in done], "begins_with": "a picture" if brought else "a sentence"}
    return Answer(told, Next("make", {"card": id, "prompt": "..."} if not brought else {"card": id, "sheet": "..."}, call.say("workshop.next.use")) if card else None)


def _step_said(call: Call, step: dict[str, Any]) -> str:
    words = step.get("idea") or step.get("prompt", "")
    asks = f" ({call.say('workshop.asks_for_a_place')})" if step.get("hand") else ""
    return f"{call.say(_NAME.format(step['card']))}: {words[:80]}{asks}"


@operation()
def read_card(call: Call, card: Annotated[str, _CARD] = "") -> Answer:
    """A card of the person's own in full, before it is changed: what stands outside, every setting inside with its value and reach, its steps, its models, and where it comes from."""
    its = _own(call, card)
    draft = changing.Draft(call, its)
    told = {"card": its.id, "name": its.own["name"], "promise": its.own.get("promise", ""), "envelope": its.envelope, "outside": _outside(its), "changes_that_can_be_taken_back": len([*(draft.folder / "before").glob("*.json")])}
    if its.steps:
        told["steps"] = [f"{number}. {_step_said(call, step)}; {', '.join(f'{name} {value}' for name, value in step['settings'].items() if not isinstance(value, (dict, list)))}" for number, step in enumerate(its.steps, 1)]
    if draft.graph:
        told["inside"] = [f"{knob['id']}: {str(knob['value'])[:60]}" + (f", {knob['low']:g} to {knob['high']:g}" if knob["kind"] == "number" else "") + (f" ({its.own['called'][knob['id']]['of']})" if its.own["called"].get(knob["id"], {}).get("of") else "") for knob in its.own["inside"]]
        told["models"] = [f"{model.file}: {'here' if model.here else 'missing'}" for model in needs.models(*its.known_nodes(call))]
    if source := {name: value for name, value in its.own.get("from", {}).items() if name != "said"}:
        told["from"] = source
    return Answer(told, Next("change_card", {"card": its.id}, call.say("workshop.next.change")))


@operation(writes=True)
def change_card(
    call: Call,
    card: Annotated[str, _CARD] = "",
    outside: Annotated[list[str], "Settings to put on the outside, by their ids from read_card. Five at most stand there; size counts as one."] = [],
    inside: Annotated[list[str], "Settings the person never turns: they go inside and keep their value."] = [],
    always: Annotated[dict[str, Any], 'A value for good: {"shape": "square"}, {"steps": 12}. It goes inside with it, unless it is named in outside too: then it is what the card starts with.'] = {},
    models: Annotated[dict[str, str], "Another file in the place of one, both by name: the way out when nobody can get a model. Tell the person."] = {},
    styles: Annotated[list[dict[str, Any]], 'Styles it wears every time, [{"id": "...", "strength": 0.8}], found with find_things. [{"id": "none"}] takes them off.'] = [],
    then: Annotated[dict[str, Any], 'A step at the end: {"card": "...", "settings": {...}, "words": "..."}, such as enlarging.'] = {},
    drop_step: Annotated[int, "The number of a step to leave out for good."] = 0,
    called: Annotated[dict[str, str], 'Other names: {"name": "...", "promise": "...", "steps": "..."}. A setting keeps its real name unless the person wants another.'] = {},
    envelope: Annotated[str, "Another envelope."] = "",
    writing: Annotated[str, "New lines for the AI that writes for it."] = "",
) -> Answer:
    """Change a card of the person's own by what they say about it. Every change can be taken back with undo_change. Older sheets stay as they are."""
    its = _own(call, card)
    draft = changing.Draft(call, its)
    if outside or inside or always:
        changing.put(draft, outside, inside, always)
    if models:
        changing.stand_in(draft, models)
    if styles:
        changing.each_time(draft, [] if styles == [{"id": "none"}] else styles)
    if drop_step:
        changing.drop_step(draft, drop_step)
    if then:
        changing.add_step(draft, str(then.get("card", "")), dict(then.get("settings") or {}), str(then.get("words", "")))
    for name, said in called.items():
        if name in ("name", "promise"):
            draft.own[name] = said.strip()
        else:
            draft.own.setdefault("called", {}).setdefault(name, {"is": name})["said"] = said.strip()
    if envelope:
        if envelope not in shelf.ENVELOPES:
            raise Trouble("not_a_choice", argument="envelope", given=envelope, choices=", ".join(shelf.ENVELOPES))
        draft.card["envelope"] = envelope
    if writing:
        draft.own["writing"] = writing.strip()
    draft.keep()
    return _changed(call, its.id)


@operation(writes=True)
def undo_change(call: Call, card: Annotated[str, _CARD] = "") -> Answer:
    """Take the last change of a card back. Once more takes back the one before it."""
    its = _own(call, card)
    if not changing.Draft(call, its).take_back():
        raise Trouble("nothing_to_take_back", card=its.own["name"])
    return _changed(call, its.id)


def _changed(call: Call, id: str) -> Answer:
    look_again()
    events.tell("cards", card=id)
    its = shelf.card(id)
    told = {"card": id, "name": its.own["name"], "outside": _outside(its), **({"steps": [_step_said(call, step) for step in its.steps]} if its.steps else {})}
    return Answer(told, Next("make", {"card": id, **({"prompt": "..."} if "idea" in its.takes else {})}, call.say("workshop.next.use")))


def _outside(card: OwnCard) -> list[str]:
    """What stands there with the value the card starts with."""
    tested = card.tested(card.choices[0])
    return [*(f"{dial.id} {tested[dial.id]}" for dial in card.choices[0].dials), *(f"{control.id} {control.default}" for control in card.own_controls() if control.kind != "seed")]


def _own(call: Call, card: str) -> OwnCard:
    own = {id: each for id, each in shelf.cards().items() if isinstance(each, OwnCard)}
    if not own:
        raise Trouble("no_own_card", Repair("read_workflow", {"file": "..."}))
    if not card:
        return max(own.values(), key=lambda each: (call.places.data / FOLDER / each.id / "card.json").stat().st_mtime)
    if card not in own:
        raise Trouble("not_an_own_card" if card in shelf.cards() else "unknown_card", given=card, nearest=", ".join(near(card, own)))
    return own[card]


@operation(writes=True)
def skip_step(call: Call, sheet: Annotated[str, "Empty: the last one."] = "") -> Answer:
    """A card that runs several steps waits for a hand, or could not do one: leave this step out and go on with the next."""
    paper = sheets.read(call, sheet)
    if not running.skip(call, paper.id):
        raise Trouble("no_step_waits", sheet=paper.title)
    return Answer({"sheet": paper.id}, Next("wait", {"id": paper.id}, call.say("cards.next.wait")))


@operation(doors=("page",))
def steps_on(call: Call, sheet: Annotated[str, "Which sheet."]) -> Answer:
    """How far a card with several steps is on this sheet, and whether what lies there could become such a card."""
    paper = sheets.read(call, sheet)
    done = steps.taken_from(paper)[0] if paper.now else []
    return Answer({"steps": running.told(call, paper.id), "could_keep": [_step_said(call, step) for step in done]})


def _show(call: Call, id: str, paper: sheets.Sheet, version: str, brought: sheets.Version | None) -> None:
    """What the card shows on its envelope: what somebody really made with it."""
    from . import faces

    made = paper.version(version) if version else on_top(paper)
    faces.keep(call, id, made.picture, brought.picture if brought else "")


def _made(call: Call, id: str, found: work.Work) -> Answer:
    card = shelf.card(id)
    told = {"card": id, "name": card.own["name"], "envelope": card.envelope, "outside": [dial.id for dial in card.choices[0].dials] + [control.id for control in card.own_controls() if control.kind != "seed"], "takes": card.takes}
    try:
        card.ready(call, card.choices[0])
    except Trouble as trouble:
        said = trouble.told(call.language)
        repair = said["repairs"][0] if said["repairs"] else None
        return Answer({**told, "before_it_draws": said["say"]}, Next(repair["do"], repair["with"], repair["say"]) if repair else None)
    return Answer(told, Next("make", {"card": id, **({"prompt": "..."} if "idea" in card.takes else {})}, call.say("workshop.next.use")))


def keep(call: Call, id: str, card: dict[str, Any], graph: dict[str, Any] | None = None) -> None:
    folder = call.places.data / FOLDER / id
    if graph:
        places.write(folder / "graphs" / "graph.json", plainly(graph))
    places.write(folder / "card.json", plainly(card))
    look_again()
    events.tell("cards", card=id)


def free_id(name: str) -> str:
    plain = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:32] if name.isascii() else ""
    known = shelf.cards()
    if plain and plain not in known:
        return plain
    while (id := f"{plain or 'own'}_{secrets.token_hex(2)}") in known:
        pass
    return id


def making_ids(found: work.Work) -> list[str]:
    return [knob.id for knob in making.pick(found.knobs, []) if knob.id != "height"]


def _writing(found: work.Work, said: str) -> str:
    wanted = found.words[0]
    if not wanted:
        return ""
    came = str(found.graph[wanted[0][0]]["inputs"][wanted[0][1]]).strip()[:600]
    return "\n".join(filter(None, [said.strip(), f"The words it came with, for their form and not for what they show: {came}" if came else ""]))


def _found(call: Call, file: str) -> Path:
    """The page only names what was laid into the input folder. The person's own AI and the terminal can read the disk anyway."""
    folder = call.places.input.resolve()
    path = (folder / file.strip().strip('"')).resolve()
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("no_such_file", Repair("read_workflow", {"file": "..."}), given=file)
    return path
