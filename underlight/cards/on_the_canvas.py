from __future__ import annotations

import json
import re
import secrets
from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, Repair, Trouble, jobs, operation, sheets, texts
from ..models import listed_now, suits
from . import bringing, drawing, holding, laying, shelf, takes, wearing

_REMADE = {"shape", "how_much", "redraw", "back", "steps", "stepper", "fewer_calls"}
"""Parts of the cards that turned a word into numbers before the numbers themselves could be turned."""
_SINCE = {"shift", "nothing"}
"""Parts that came, or became another node, so that more can be turned. What they do by themselves is what was done without them."""


@operation(doors=("page",))
def lay_sheet(
    call: Call,
    sheet: Annotated[str, "Which sheet. Empty takes the last one, new an empty one that is written down with its first picture."] = "",
    version: Annotated[str, "Which of its versions. Empty takes the one on top."] = "",
    model: Annotated[str, "Lay it for another kind of picture."] = "",
    settings: Annotated[dict[str, Any], "Settings that differ from the version's."] = {},
    words: Annotated[str, "Words that differ from the version's."] = "",
    empty_for: Annotated[str, "Which card a new sheet is for."] = holding.STARTING_CARD,
    standing: Annotated[dict[str, Any], "The settings a file of somebody else stands with in the editor. Nothing is laid with them; `brought` says which of them this ComfyUI does not take."] = {},
) -> Answer:
    """One version of a sheet as a document for ComfyUI's editor, with its finished picture on it."""
    lies = paper = _paper(call, sheet, version, empty_for)
    drawn = paper.version(version)
    if not drawn.card:
        lies, paper = replace(paper, now=drawn.id), _begun(call, paper, drawn)
        drawn = paper.version()
    card = shelf.card(drawn.card)
    choice = card.choice(model or drawn.turned.get("model", {}).get("to") or drawn.choice)
    changed = bool(model or settings or words or drawn.given_back or paper.outside is not None)
    before = holding.before(replace(paper, now=drawn.id), card, as_drawn=True)
    kept = holding.carried(before, card, choice, True) if before else {}
    asked = drawing.for_another(card, choice, {"settings": settings})["settings"]
    seed = {"seed": drawn.settings["seed"]} if "seed" in drawn.settings and "seed" in {control.id for control in card.own_controls(choice)} else {}
    known, own = card.known(call, choice), [before.settings, before.drew] if before and choice.id == before.choice.id else []
    free, _ = bringing.settled(card, choice, {**kept, **seed}, known, own)
    settings_here, brought = bringing.settled(card, choice, {**kept, **seed, **asked}, known, own)
    brought = brought if own else []  # another model has other values, and nothing was wrong with these
    theirs = {name: value for name, value in standing.items() if name not in card.takes and card.has(name, choice)}
    if theirs:
        _, brought = bringing.settled(card, choice, theirs, known, [theirs])
    wanted = replace(drawn, choice=choice.id, settings=settings_here, prompt=words or drawn.prompt)
    shown = _picture(call, drawn)
    under = sheets.under(paper, drawn) if drawn.state in ("failed", "stopped") else None
    thing = takes.take(call, card.takes, lies, {**drawn.settings, **settings}) if lies.version().id else _brought_along(call, card, settings)
    laid = laying.lay(call, card, choice, wanted.prompt, wanted.settings, thing, shown or under and _picture(call, under), paper.outside)
    if not changed and (altered := _altered(call, drawn, laid, shown, listed_now(call, choice.model), brought)):
        laid = altered
    if laid.document is None:
        raise Trouble("no_sheet_for_it", card=call.say(f"card.{card.id}.name"))
    document = laid.of(paper.id, drawn if wanted.prompt == drawn.prompt else replace(drawn, idea=wanted.prompt, prompt=wanted.prompt, written_by="", wrote=""))
    if free != wanted.settings:
        document["extra"]["underlight"]["free"] = free
    if brought:
        document["extra"]["underlight"]["brought"] = bringing.together(brought)
    return Answer({
        "document": document, "free": free, "as_drawn": _as_drawn(before, drawn, wanted), "title": paper.title, "sheet": paper.id, "version": drawn.id, "words": wanted.prompt,
        "drawing": bool(jobs.on(paper.id)), "state": drawn.state, "held": drawn.touched, "touched": _touched(card, choice, drawn, wanted, free),
        "kinds": [{"id": c.id, "name": call.say(f"card.{card.id}.model.{c.id}"), "reads": c.reads, "model": c.model} for c in card.choices],
        "lead": choice.lead, "on_top": drawn.id == paper.now, "drew_with": drawn.choice, "turned": drawn.turned, "turns": paper.turns, "outside": paper.outside,
        "dials": [dial.id for dial in choice.dials],
        "brought": [{"was": one.was, "now": one.now, "say": one.sentence(call, card), "line": one.line(call)} for one in brought],
        "gone": _gone(call, card, choice, {"idea": drawn.idea, "settings": wearing.worn(settings_here), "sheet": paper.id} if own and not standing else {"idea": "", "settings": theirs or settings_here, "sheet": ""}),
        "stands_for": thing.stands_for,
        "taken": [name for name, what in card.takes.items() if what != "words"],
        "own": {control.id: {option: values[control.id] for option, values in control.options.items() if control.id in values} for control in card.own_controls(choice) if control.kind in ("choice", "number", "switch")},
        "called": _called(call, card, choice),
        "presets": [{"id": control.id, "name": call.say(f"card.{card.id}.{control.id}"), "options": {option: {"name": call.say(f"card.{card.id}.{control.id}.{option}"), "values": values} for option, values in control.options.items()}} for control in card.presets(choice)],
    })


def _gone(call: Call, card: shelf.Card, choice: shelf.Choice, again: dict[str, Any]) -> dict[str, Any] | None:
    """A style on the sheet whose file is not on this computer, with the way to draw without it. ComfyUI would only name the file."""
    try:
        wearing.fitted(call, choice, again["settings"], {**again, "card": card.id, "model": choice.id})
    except Trouble as trouble:
        return trouble.told(call.language) if trouble.code in ("style_gone", "base_gone") else None
    return None


def _called(call: Call, card: shelf.Card, choice: shelf.Choice) -> dict[str, dict[str, str]]:
    """The names of the options of a choice, by the word that stands for each in the graph."""
    own = {control.id: {str(values[control.id]): call.say(f"card.{card.id}.{control.id}.{option}") for option, values in control.options.items() if control.id in values} for control in card.own_controls(choice) if control.kind == "choice"}
    known = texts.load(call.language)
    for name in {shown["control"] for its in card.recipe(choice).get("cards", {}).values() for shown in its.get("show", ())} - own.keys():
        # Some of these are words of the card's own page.
        words = {key.removeprefix(start): said for start in (f"{card.id}.{name}.", f"card.{card.id}.{name}.") for key, said in known.items() if key.startswith(start)}
        if words:
            own[name] = words
    return own


def _paper(call: Call, sheet: str, version: str, card: str) -> sheets.Sheet:
    """A sheet without a picture lies nowhere but in the editor, so the desk may not know it."""
    try:
        if sheet != "new":
            return sheets.read(call, sheet)
    except Trouble as trouble:
        if version or trouble.code not in ("unknown_sheet", "desk_is_empty"):
            raise
    its = shelf.card(card)
    return sheets.Sheet(id=sheets.free_name(call, sheet), title=call.say(f"card.{its.id}.name"), versions=(_undrawn(call, its),))


def _brought_along(call: Call, card: shelf.Card, given: dict[str, Any]) -> takes.Taken:
    """What an empty sheet begins with. No picture lies on it yet, so nothing is missing."""
    return takes.take(call, {name: what for name, what in card.takes.items() if given.get(name)}, None, given)


def _undrawn(call: Call, card: shelf.Card) -> sheets.Version:
    seeds = {control.id: secrets.randbelow(2**48) for control in card.controls if control.kind == "seed"}
    return sheets.Version(id="", card=card.id, choice=suits(call, card.choices).id, settings=seeds)


def _begun(call: Call, paper: sheets.Sheet, brought: sheets.Version) -> sheets.Sheet:
    """Nothing drew a picture that was only brought in, so its sheet opens with the first card that goes on from any picture."""
    card = next((card for card in shelf.lying() if isinstance(card, shelf.Card) and card.takes.get("picture") == "picture" and card.gives == "picture"), None)
    if card is None or not brought.is_still:
        raise Trouble("only_brought", Repair("list_cards"))
    return sheets.Sheet(id=paper.id, title=paper.title, versions=(_undrawn(call, card),))


def _as_drawn(before: holding.Before | None, drawn: sheets.Version, wanted: sheets.Version) -> bool:
    """Whether a run would draw the same once more, so that only another seed makes another picture."""
    was = before.drew if before else {}
    return (wanted.choice, wanted.prompt) == (drawn.choice, drawn.prompt) and all(value == was.get(name, value) for name, value in wanted.settings.items())


def _touched(card: shelf.Card, choice: shelf.Choice, drawn: sheets.Version, wanted: sheets.Version, free: dict[str, Any]) -> list[str]:
    """What stands in yellow: the person's own words, and what they set by hand."""
    words = ["prompt"] if wanted.prompt.endswith(drawn.idea) or wanted.prompt != drawn.prompt else []
    changed = [name for name, value in wanted.settings.items() if name in free and name != "seed" and free[name] != value]
    held = holding.names(card, choice, [*drawn.touched, *changed, *(["model"] if wanted.choice != drawn.choice else [])])
    return list(dict.fromkeys([*words, *(name for name in held if name in wanted.settings or name == "model")]))


def _picture(call: Call, version: sheets.Version) -> dict[str, str] | None:
    """What lies finished on the sheet: the clip where one was made, not the still that stands for it."""
    clip = next((piece.file for piece in version.pieces if piece.kind == "clip"), "")
    file = next((file for file in (clip, version.picture) if file and (call.places.output / file).is_file()), None)
    if file is None:
        return None
    folder, _, name = file.rpartition("/")
    return {"filename": name, "subfolder": folder, "type": "output"}


def _altered(call: Call, version: sheets.Version, laid: laying.Laid, shown: dict[str, str] | None, listed: dict[str, str], brought: list[bringing.Brought]) -> laying.Laid | None:
    """The document inside the picture, when the person rebuilt the sheet in the editor and our own no longer describes it."""
    if not shown or len(version.pieces) > 1:
        return None
    from PIL import Image

    try:
        with Image.open(call.places.output / version.picture) as image:
            ran, document = (_renamed(json.loads(image.info.get(name, "null")), listed) for name in ("prompt", "workflow"))
    except (OSError, ValueError):
        return None
    mark = (document or {}).get("extra", {}).get("underlight")
    if not ran or not mark:
        return None
    ran = _brought_in(ran, mark, brought)
    if mark.get("tried") or _plain(ran) == _plain(laid.graph) or _only_older(ran, mark, laid):
        return None
    mark["shown"] = shown
    mark["settings"] = {**mark.get("settings", {}), **bringing.together(brought)}
    return laying.Laid(ran, document)


def _brought_in(ran: dict[str, Any], mark: dict[str, Any], brought: list[bringing.Brought]) -> dict[str, Any]:
    """What ran, with the values this ComfyUI takes instead. They alone are no sign that somebody rebuilt the sheet."""
    running = {name: id for id, name in mark.get("parts", {}).items()}
    changed = {id: {**node, "inputs": {**node["inputs"]}} for id, node in ran.items()}
    for one in brought:
        for name, value in one.now.items():
            for part, _, port in (place.rpartition(".") for place in mark.get("recipe", {}).get("bind", {}).get(name, ())):
                inputs = changed.get(running.get(part, ""), {}).get("inputs", {})
                if inputs.get(port) == one.was[name]:
                    inputs[port] = value
    return changed


def _only_older(ran: dict[str, Any], mark: dict[str, Any], laid: laying.Laid) -> bool:
    """Drawn before the card had its dials, and never rebuilt by hand. Our own document says the same and can be turned."""
    now = laid.document["extra"]["underlight"]
    if mark.get("recipe", {}).get("bind", {}).keys() == now["recipe"]["bind"].keys():
        return False
    then, today = ({name: graph[id] for id, name in its["parts"].items() if id in graph} for graph, its in ((ran, mark), (laid.graph, now)))
    if len(ran) != len(then) or not today.keys() - _REMADE - _SINCE <= then.keys() or then.keys() - today.keys() - _REMADE:
        return False
    alike = [(then[name]["inputs"], node["inputs"]) for name, node in today.items() if name not in _REMADE and (name not in _SINCE or name in then and then[name]["class_type"] == node["class_type"])]
    return all(before.get(port) == value for before, after in alike for port, value in after.items() if not isinstance(value, list) and not isinstance(before.get(port), list))


def _renamed(kept: Any, listed: dict[str, str]) -> Any:
    """What a picture remembers, with each model file under the name ComfyUI has for it today. The person may have moved it since."""
    if isinstance(kept, dict):
        return {name: _renamed(value, listed) for name, value in kept.items()}
    if isinstance(kept, list):
        return [_renamed(value, listed) for value in kept]
    return listed.get(re.split(r"[\\/]", kept)[-1], kept) if isinstance(kept, str) else kept


@jobs.renews
def _with_todays_files(call: Call, version: sheets.Version, kept: Any) -> Any:
    card = shelf.cards().get(version.card)
    choice = next((choice for choice in card.choices if choice.id == version.choice), None) if card else None
    return _renamed(kept, listed_now(call, choice.model)) if choice else kept


def _plain(graph: dict[str, Any]) -> dict[str, Any]:
    """What ComfyUI computes from. Titles and its own notes to itself are left out."""
    return {id: (node["class_type"], {name: value for name, value in node["inputs"].items() if name != "underlight_again"}) for id, node in graph.items()}
