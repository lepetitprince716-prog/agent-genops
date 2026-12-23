from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from ..cards import on_top, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, events, near, operation, places, settings, sheets
from . import carried, changing, faces, gist, giving, making, needs, running, steps, work
from .own_card import FOLDER, OwnCard, look_again, plainly

_CARD = "The id of the card. Empty: the one made last."
_NAME = "card.{}.name"
_EDITOR_ANSWERS = 12
_NOT_IN_A_NAME = r"[^\w .()+-]+"


@operation(offline=True)
def list_own_cards(call: Call) -> Answer:
    """The cards the person made themselves, and the workflow that was read last."""
    own = [card for card in shelf.cards().values() if isinstance(card, OwnCard)]
    return Answer({"own_cards": [{"id": card.id, "name": card.own["name"], "envelope": card.envelope, "takes": card.takes, "from": card.own.get("from", {}).get("title", "")} for card in own], **({"put_away": away} if (away := cards_put_away(call)) else {})})


@operation()
def read_workflow(
    call: Call,
    file: Annotated[str, "Full path of a workflow (.json), or of a picture or clip that carries one."] = "",
    workflow: Annotated[str, "Its number, w-..., to read it once more."] = "",
    open_now: Annotated[bool, "Read the one that is open in ComfyUI's editor at this moment."] = False,
) -> Answer:
    """Read a ComfyUI workflow somebody found: what it takes and gives, which models and packs it needs and which of them are here, and every setting. Nothing runs and nothing is installed."""
    if open_now:
        workflow = _from_the_editor(call)
    if not file and not workflow:  # the last one would be another one than they mean
        raise Trouble("argument_missing", operation="read_workflow", argument="file")
    found = work.read(call, carried.open_file(_found(call, file))) if file else work.again(call, workflow)
    if found.card:
        return Answer({"workflow": found.id, "card": giving.told(call, found.card)}, Next("make_card", {"workflow": found.id, "name": found.card["cards"][found.card["card"]]["card"]["own"]["name"]}, call.say("workshop.next.take")))
    if call.door == "page":
        return Answer({**gist.facts(found, call.language), "envelope": making.envelope(found), "outside": making_ids(found)})
    return Answer({"workflow": found.id, "gist": gist.told(found)}, Next("make_card", {"workflow": found.id, "name": "...", "outside": making_ids(found)}, call.say("workshop.next.choose")))


def _from_the_editor(call: Call) -> str:
    """Every open editor is asked, and the first that shows a workflow sends it."""
    came = work.newest(call)
    events.tell("send_workflow")
    until = time.monotonic() + min(call.patience, _EDITOR_ANSWERS)
    while time.monotonic() < until:
        if (now := work.newest(call)) != came:
            return now[0]
        time.sleep(0.2)
    raise Trouble("no_editor_open", Repair("read_workflow", {"file": "..."}))


@operation(doors=("page",))
def workflow_document(call: Call, workflow: Annotated[str, "Its number."]) -> Answer:
    """The sheet of a workflow as its file has it, for the editor to open."""
    document = work.again(call, workflow).document
    if document is None:
        raise Trouble("unknown_workflow", given=workflow)
    return Answer({"document": document})


@operation(doors=("page",))
def open_workflow(
    call: Call,
    document: Annotated[dict[str, Any], "What the editor holds, or what a file says."] = {},
    job: Annotated[dict[str, Any], "What the editor would run for it, when it is open there. Then nothing has to be guessed."] = {},
    title: Annotated[str, "What it is called."] = "",
    workflow: Annotated[str, "The number it was read under before, when it was opened in the editor to be read exactly."] = "",
) -> Answer:
    """Read a workflow that lies in the browser: dropped on the page, or open in ComfyUI's editor."""
    before = work.again(call, workflow) if workflow else None
    given = {"workflow": document, "output": job} if job else document
    came = replace(carried.from_json(given, title or (before.source.title if before else "")), picture=before.picture if before else "")
    found = work.read(call, came, before.source if before else None, workflow)
    events.tell("workflow", workflow=found.id)
    return read_workflow(call, workflow=found.id)


def _from_somebody(call: Call, name: str, workflow: str = "", **_: Any) -> dict[str, Any] | None:
    """A card somebody gave away is taken in by the person, not by their AI."""
    found = work.again(call, workflow)
    if not found.card:
        return None
    told = giving.told(replace(call, language=settings.language(call)), found.card)
    needs_said = [*(f"{model['file']} {model['size']}".strip() for model in told["models"] if not model["here"]), *told["missing_nodes"]]
    return {"name": told["name"], "by": told["by"] or "?", "terms": told["terms"] or "-", "needs": ", ".join(needs_said[:8]) or "-"}


@operation(writes=True, asks=_from_somebody)
def make_card(
    call: Call,
    name: Annotated[str, "What the person calls it, in their language: a few words that say what it does."],
    workflow: Annotated[str, "Its number, w-... from read_workflow. Empty: the one read last."] = "",
    promise: Annotated[str, "One plain sentence in their language: what goes in and what comes out."] = "",
    outside: Annotated[list[str], "The settings people really turn, five at most, by their ids. Width and height count as one: size. Empty: the most telling ones."] = [],
    envelope: Annotated[str, "Where it lies: draw, line, colour, change, move, solid or use. Empty: by what it takes and gives."] = "",
    models: Annotated[dict[str, str], "Another file in the place of a missing one that nobody can get, both by name. Say so to the person."] = {},
    writing: Annotated[str, "Two or three lines for the AI that writes for it: how these words want to be written, from what the workflow shows."] = "",
) -> Answer:
    """Make a card of a workflow that was read. From then on it is used like any other card, with make."""
    found = work.again(call, workflow)
    if found.card:
        return _taken_in(call, found.card, name)
    id, name = free_id(name), free_name(name)
    card, graph = making.build(found, id, name, promise.strip(), envelope, outside, {})
    card["own"] |= {"writing": writing.strip(), "came_with": _came_with(found)}
    keep(call, id, card, graph)
    faces.of_file(call, id, found.picture)
    if models:
        draft = changing.Draft(call, shelf.card(id))
        changing.stand_in(draft, models)
        draft.write()
        look_again()
    return _made(call, id)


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
    way, brought = steps.way_to(paper, version)
    if not way:
        raise Trouble("no_steps_yet", sheet=paper.title)
    done = steps.taken_from(way)
    last = shelf.card(done[-1]["card"])
    id, name = free_id(name), free_name(name)
    own = {"format": 1, "kind": "steps", "name": name, "promise": promise.strip(), "steps": [dict(step) for step in done]}
    keep(call, id, {"id": id, "envelope": envelope if envelope in shelf.ENVELOPES else last.envelope if len(done) == 1 or brought else "draw", "own": own})
    _show(call, id, paper, version, brought)
    card = shelf.card(id)
    told = {"card": id, "name": own["name"], "envelope": card.envelope, "steps": [_step_said(call, step) for step in done], "begins_with": "a picture" if brought else "a sentence"}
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
        if name == "name" and said.strip():
            draft.own["name"] = free_name(said, its.id)
        elif name == "promise":
            draft.own["promise"] = said.strip()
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
    way, brought = steps.way_to(paper) if paper.now else ([], None)
    kept = {tuple(step["card"] for step in card.steps) for card in shelf.cards().values() if isinstance(card, OwnCard)}
    if tuple(version.card for version in way) in kept:
        way = []
    told = [{"version": version.id, "name": call.say(_NAME.format(step["card"])), "says": step.get("idea", ""), "hand": bool(step.get("hand"))} for version, step in zip(way, steps.taken_from(way))]
    return Answer({"steps": running.told(call, paper.id), "could_keep": told, "begins_with": brought.id if brought else ""})


@operation(writes=True)
def give_card(
    call: Call,
    card: Annotated[str, "The id of any card, also one that came with the pack. Empty: the own card made last."] = "",
    by: Annotated[str, "The name the person wants to stand on it. Empty: none."] = "",
    terms: Annotated[str, "What others may do with it, in the person's words. Empty: nothing is said."] = "",
    model: Annotated[str, "Only for a card that came with the pack: which of its kinds of picture. Empty: the first."] = "",
) -> Answer:
    """Make one file of a card for somebody else. One made of a workflow, and every card of the pack, is a workflow to drag into any ComfyUI, with the nodes and models it needs named beside it; an own card dropped on a desk is the card again. Folders, names, keys, earlier prompts and pictures stay here."""
    if card and not isinstance(ours := shelf.card(card), OwnCard):
        choice = ours.choice(model or ours.choices[0].id)
        path = _written(call, " ".join((call.say(f"card.{ours.id}.name"), call.say(f"card.{ours.id}.model.{choice.id}") if ours.choices[1:] else "")), giving.one_of_ours(call, ours, choice))
        return Answer({"file": str(path), "name": path.stem, "opens_in": "any ComfyUI", "show": _shown(path)})
    its = _own(call, card)
    file, cleaner = giving.packed(call, its, by, terms)
    path = _written(call, its.own["name"], file)
    words = [f"{step['card']}: {step['prompt']}" for step in its.steps[1:] if step.get("prompt")]
    return Answer({
        "file": str(path), "name": its.own["name"], "opens_in": "any ComfyUI, and as a card on a desk" if "nodes" in file else "a desk", "taken_out": {kind: count for kind, count in cleaner.found.items() if count},
        **({"words_that_go_along": words} if words else {}), "show": _shown(path),
    }, Next("change_card", {"card": its.id}, call.say("workshop.next.words_go_along")) if words else None)


def _written(call: Call, name: str, file: dict[str, Any]) -> Path:
    folder = call.places.output / "underlight" / "cards"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{re.sub(_NOT_IN_A_NAME, '', name)[:60].strip(' .') or 'card'}.json"
    path.write_text(json.dumps(file, ensure_ascii=False), encoding="utf-8", newline="\n")
    return path


def _shown(path: Path) -> str:
    return f"/view?{urlencode({'filename': path.name, 'subfolder': 'underlight/cards', 'type': 'output'})}"


@operation(writes=True)
def put_card_away(call: Call, card: Annotated[str, _CARD]) -> Answer:
    """Take a card of the person's own off the shelf. It is kept, and take_card_out brings it back."""
    its = _own(call, card)
    folder = call.places.data / FOLDER / its.id
    aside = _aside(call) / f"{its.id}-{secrets.token_hex(2)}"
    aside.parent.mkdir(parents=True, exist_ok=True)
    folder.replace(aside)
    look_again()
    events.tell("cards", card=its.id)
    return Answer({"card": its.id, "put_away": aside.name, "name": its.own["name"], "lies_in": str(aside)}, Next("take_card_out", {"put_away": aside.name}, call.say("workshop.next.take_out")))


@operation(writes=True)
def take_card_out(call: Call, put_away: Annotated[str, "What put_card_away or list_own_cards calls it. Empty: the one put away last."] = "") -> Answer:
    """Bring back a card that was put away."""
    known = {each["put_away"]: each for each in cards_put_away(call)}
    if not known:
        raise Trouble("no_card_put_away")
    if put_away and put_away not in known:
        raise Trouble("unknown_card", given=put_away, nearest=", ".join(near(put_away, known)))
    name = put_away or next(iter(known))
    id = name.rpartition("-")[0]
    id = free_id(id) if id in shelf.cards() else id
    folder = call.places.data / FOLDER / id
    (_aside(call) / name).replace(folder)
    card = json.loads((folder / "card.json").read_text(encoding="utf-8"))
    card["id"], card["own"]["name"] = id, free_name(card["own"]["name"])
    places.write(folder / "card.json", plainly(card))
    look_again()
    events.tell("cards", card=id)
    if id not in shelf.cards():  # a card its steps need is no longer there
        raise Trouble("own_card_lacks_cards", card=card["own"]["name"], cards=", ".join(step["card"] for step in card["own"].get("steps", ()) if step["card"] not in shelf.cards()) or "?")
    return _made(call, id)


def cards_put_away(call: Call) -> list[dict[str, str]]:
    """The last one first. A folder somebody put there by hand and that holds no card is passed over."""
    found = []
    for path in sorted(_aside(call).glob("*/card.json"), key=lambda path: -path.parent.stat().st_ctime):
        try:
            card = places.read(path)
            found.append({"put_away": path.parent.name, "name": str(card["own"]["name"]), "envelope": str(card["envelope"])})
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found


def _aside(call: Call) -> Path:
    return call.places.data / "cards put away"


@operation(doors=("page",))
def look_at_card(call: Call, card: Annotated[str, "A card of the person's own."]) -> Answer:
    """What a page shows of an own card before it is used or changed: what is missing for it, and every setting, outside and inside."""
    its = _own(call, card)
    draft = changing.Draft(call, its)
    graph, definitions = its.known_nodes(call) if draft.graph else ({}, {})
    return Answer({
        "card": its.id, "name": its.own["name"], "envelope": its.envelope, "knobs": changing.on_page(draft, call.language), "changes": len([*(draft.folder / "before").glob("*.json")]),
        "models": [needs.told(model, call.language) for model in needs.models(graph, definitions, its.own.get("needs"))],
        "packs": [{"name": one.name, "offer": one.offer, "page": one.page} for one in needs.packs(None, graph, definitions, tuple(sorted({node["class_type"] for node in graph.values()} - definitions.keys())))],
        "steps": [call.say(_NAME.format(step["card"])) for step in its.steps],
    })


@operation(doors=("page",))
def put_away_cards(call: Call) -> Answer:
    """The cards that were put away, the last one first."""
    return Answer({"cards": cards_put_away(call)})


def _taken_in(call: Call, inside: dict[str, Any], name: str) -> Answer:
    """Each card gets a free name here, and the steps follow it."""
    new = {id: free_id(id) if id in shelf.cards() else id for id in inside["cards"]}
    for id, one in inside["cards"].items():
        own = one["card"]["own"]
        for step in [*own.get("steps", ()), *own.get("then", ())]:
            step["card"] = new.get(step["card"], step["card"])
        if id == inside["card"] and name.strip(" ."):
            own["name"] = name.strip()
        own["name"] = free_name(own["name"])
        keep(call, new[id], {**one["card"], "id": new[id]}, one.get("graph"))
    if new[inside["card"]] not in shelf.cards():
        told = giving.told(call, inside)
        raise Trouble("own_card_lacks_cards", card=told["name"], cards=", ".join(told["missing_cards"]) or "?")
    return _made(call, new[inside["card"]])


def _show(call: Call, id: str, paper: sheets.Sheet, version: str, brought: sheets.Version | None) -> None:
    """What the card shows on its envelope: what somebody really made with it."""
    made = paper.version(version) if version else on_top(paper)
    faces.keep(call, id, made.picture, brought.picture if brought else "", whole="poster" in made.settings)


def _made(call: Call, id: str) -> Answer:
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


def free_name(name: str, besides: str = "") -> str:
    """Two cards of one name could not be told apart."""
    known = {card.own["name"] for card in shelf.cards().values() if isinstance(card, OwnCard) and card.id != besides}
    plain = name.strip()
    return next(each for each in (plain, *(f"{re.sub(r' [0-9]+$', '', plain)} {number}" for number in range(2, 1000))) if each not in known)


def making_ids(found: work.Work) -> list[str]:
    return [knob.id for knob in making.pick(found.knobs, []) if knob.id != "height"]


def _came_with(found: work.Work) -> str:
    """The words of a workflow show the form its model was written to in. They stay here when the card is given away."""
    wanted = found.words[0]
    return str(found.graph[wanted[0][0]]["inputs"][wanted[0][1]]).strip()[:600] if wanted else ""


def _found(call: Call, file: str) -> Path:
    """The page only names what was laid into the input folder. The person's own AI and the terminal can read the disk anyway."""
    folder = call.places.input.resolve()
    path = (folder / file.strip().strip('"')).resolve()
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("no_such_file", Repair("read_workflow", {"file": "..."}), given=file)
    return path
