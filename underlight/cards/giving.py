"""A card of the pack as a workflow for any ComfyUI, with what it needs named beside it."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from itertools import count
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from ..hub import Answer, Call, Handed, Trouble, operation
from ..models import catalogue, files, link, listed_now, told_size
from . import shelf

_STAND_IN = "example.png"
"""The picture every ComfyUI has in its input folder."""
_PAGE = "https://github.com/lepetitprince716-prog/agent-genops"
_EDITOR_FETCHES = ("huggingface", "civitai")
_NOTE = (460, 400, 80)
"""Width, distance from the sheets, title. Nearer, half of it would look into a wide window."""
_NOT_IN_A_NAME = r"[^\w .()+-]+"

own = Handed("workshop")


@operation(writes=True)
def give_card(
    call: Call,
    card: Annotated[str, "The id of any card, also one that came with the pack. Empty: the own card made last."] = "",
    by: Annotated[str, "Only for an own card: the name the person wants to stand on it. Empty: none."] = "",
    terms: Annotated[str, "Only for an own card: what others may do with it, in the person's words. Empty: nothing is said."] = "",
    model: Annotated[str, "Only for a card that came with the pack: which of its kinds of picture. Empty: the first."] = "",
) -> Answer:
    """Make one file of a card for somebody else. One made of a workflow, and every card of the pack, is a workflow to drag into any ComfyUI, with the nodes and models it needs named beside it; an own card dropped on a desk is the card again. Folders, names, keys, earlier prompts and pictures stay here."""
    if not card and not own:
        raise Trouble("argument_missing", operation="give_card", argument="card")
    if not card or (ours := shelf.card(card)).is_own:
        return own.give(call, card, by, terms)
    entry = shelf.entries().get(card)
    model = model or (entry.first["with"].get("model", "") if entry else "")
    choice, name = ours.choice(model or ours.choices[0].id), call.say(f"card.{entry.id if entry else ours.id}.name")
    path = written(call, " ".join((name, call.say(f"card.{ours.id}.model.{choice.id}") if ours.choices[1:] else "")), one_of_ours(call, ours, choice, name))
    return Answer({"file": str(path), "name": path.stem, "opens_in": "any ComfyUI", "show": shown(path)})


def written(call: Call, name: str, file: dict[str, Any]) -> Path:
    folder = call.places.output / "underlight" / "cards"
    folder.mkdir(parents=True, exist_ok=True)
    stem, body = re.sub(_NOT_IN_A_NAME, "", name)[:60].strip(" .") or "card", json.dumps(file, ensure_ascii=False).encode()
    paths = (folder / f"{stem}{f' {number}' if number > 1 else ''}.json" for number in count(1))
    # The one that lies there may have been changed by hand since.
    path = next(path for path in paths if not path.exists() or path.read_bytes() == body)
    path.write_bytes(body)
    return path


def shown(path: Path) -> str:
    return f"/api/view?{urlencode({'filename': path.name, 'subfolder': 'underlight/cards', 'type': 'output'})}"


def one_of_ours(call: Call, card: shelf.Card, choice: shelf.Choice, name: str) -> dict[str, Any]:
    """A card of the pack as a workflow, with what was tested and nothing of the person's: our own example for words, no pictures, plain names of files."""
    from .. import canvas
    from . import laying

    settings = card.settings({control.id: 1 for control in card.own_controls(choice) if control.kind == "seed"}, choice)
    try:
        document = laying.lay(call, card, choice, card.example(choice, settings), settings).document
    except canvas.CANNOT_LAY:
        raise Trouble("no_sheet_for_it", card=name) from None
    plain = {there: name for name, there in listed_now(call, choice.model).items()}
    document = _with(document, lambda value: plain.get(value, value))
    for node in _nodes(document):
        if node.get("type") == "LoadImage" and node.get("widgets_values", [None])[0] == "":
            node["widgets_values"][0] = _STAND_IN
    kinds = sorted({node["type"] for node in _nodes(document) if str(node.get("type", "")).startswith("Underlight")})
    first = [call.say("cards.given.all_ages", lead=choice.lead.partition(",")[0])] if choice.lead else []
    return with_needs(call, document, name, "\n\n".join([*first, *([call.say("cards.given.ours", nodes=", ".join(kinds), page=_PAGE, part=card.part)] if kinds else [])]), choice.loads(files(choice.model)) if choice.model else [])


def with_example(document: dict[str, Any]) -> dict[str, Any]:
    """A sheet on which nobody wrote anything goes away with the example of its card, like the card itself. Words that stand there stay as they are."""
    mark = (document.get("extra") or {}).get("underlight") or {}
    card = shelf.cards().get(mark.get("card", ""))
    choice = next((choice for choice in card.choices if choice.id == mark.get("choice")), None) if card else None
    places = _places_of_words(document) if choice else []
    if places and not any(node["widgets_values"][at].strip() for node, at in places):
        said = card.own_words(choice) or card.example(choice, mark.get("settings") or {})
        for node, at in places:
            node["widgets_values"][at] = said
            if "value" in node.get("widgets_values_named", {}):
                node["widgets_values_named"]["value"] = said
    return document


def _places_of_words(document: dict[str, Any]) -> list[tuple[dict[str, Any], int]]:
    """The field of the words lies inside a card, and each card around it shows it once more. A field for what to leave out is none of them."""
    closed, found = {inner["id"] for inner in document.get("definitions", {}).get("subgraphs", ())}, []
    for node in _nodes(document):
        fields = [port["name"] for port in node.get("inputs") or () if port.get("widget")]
        at = 0 if (node.get("properties") or {}).get("underlight") == "words" else fields.index("prompt") if node["type"] in closed and "prompt" in fields else -1
        values = node.get("widgets_values")
        if at >= 0 and isinstance(values, list) and at < len(values) and isinstance(values[at], str):
            found.append((node, at))
    return found


def with_needs(call: Call, document: dict[str, Any], name: str, nodes: str, silent: list[dict[str, Any]] = []) -> dict[str, Any]:
    """What the workflow needs, named twice: on each node that loads a model, in the words ComfyUI's editor offers the download by, and on a note beside the sheet. `silent` are files a node finds by itself."""
    known, found = {file["name"]: file for file in catalogue()["files"].values()}, {}
    for node in _nodes(document):
        values = node.get("widgets_values")
        for value in values.values() if isinstance(values, dict) else values or ():
            if isinstance(value, str) and (file := known.get(value)):
                found[value] = file
                node.setdefault("properties", {}).setdefault("models", []).append({"name": value, "url": _way(file), "directory": file["folder"], "hash": file["sha256"], "hash_type": "SHA256"})
    models = [f"- [{file['name']}]({_way(file)}) {told_size(file['bytes'])}: models/{file['folder']}" for file in {**found, **{file["name"]: file for file in silent}}.values()]
    said = "\n\n".join(part for part in (f"**{name}**", nodes, "\n".join((call.say("cards.given.models"), "", *models)) if models else "") if part)
    if nodes or models:
        document["nodes"].append(_note(document, said))
    return document


def _way(file: dict[str, Any]) -> str:
    return link(min(file["sources"], key=lambda source: _EDITOR_FETCHES.index(source["host"]) if source["host"] in _EDITOR_FETCHES else len(_EDITOR_FETCHES)))


def _note(document: dict[str, Any], said: str) -> dict[str, Any]:
    wide, gap, title = _NOTE
    left, top = min(node["pos"][0] for node in document["nodes"]), min(node["pos"][1] for node in document["nodes"])
    document["last_node_id"] = number = max(document.get("last_node_id", 0), *(node["id"] for node in document["nodes"] if isinstance(node["id"], int))) + 1
    return {
        "id": number, "type": "MarkdownNote", "pos": [left - wide - gap, top], "size": [wide, title + 22 * sum(1 + len(line) // 60 for line in said.split("\n"))], "flags": {}, "order": 0, "mode": 0,
        "inputs": [], "outputs": [], "properties": {}, "widgets_values": [said],
    }


def _nodes(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [*document["nodes"], *(node for inner in document.get("definitions", {}).get("subgraphs", ()) for node in inner["nodes"])]


def _with(value: Any, change: Callable[[str], str]) -> Any:
    if isinstance(value, dict):
        return {name: _with(each, change) for name, each in value.items()}
    if isinstance(value, list):
        return [_with(each, change) for each in value]
    return change(value) if isinstance(value, str) else value
