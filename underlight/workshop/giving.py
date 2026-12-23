"""A card as one file for somebody else, and such a file coming in."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import canvas
from ..cards import laying, shelf
from ..hub import Call, Trouble, texts
from ..models import catalogue, files, link, listed_now, told_size
from . import needs
from .carried import MARK
from .clean import Cleaner
from .own_card import OwnCard, described

_KEYS = {"id", "envelope", "takes", "gives", "controls", "choices", "own"}
_OWN = {"format", "kind", "name", "promise", "from", "called", "inside", "parts", "stages", "needs", "came_as", "steps", "then", "hidden", "out", "wears", "writing", "stands_in", "by", "terms", "language"}
_LARGEST = 4_000_000
_STAND_IN = "example.png"
"""The picture every ComfyUI has in its input folder."""
_PAGE = "https://github.com/lepetitprince716-prog/agent-genops"
_EDITOR_FETCHES = ("huggingface", "civitai")
_NOTE = (460, 60, 80)


def one_of_ours(call: Call, card: shelf.Card, choice: shelf.Choice) -> dict[str, Any]:
    """A card of the pack as a workflow, with what was tested and nothing of the person's: no words, no pictures, plain names of files."""
    seeds = {control.id: 1 for control in card.own_controls(choice) if control.kind == "seed"}
    try:
        document = laying.lay(call, card, choice, "", card.settings(seeds, choice)).document
    except canvas.CANNOT_LAY:
        raise Trouble("no_sheet_for_it", card=call.say(f"card.{card.id}.name")) from None
    plain = {there: name for name, there in listed_now(call, choice.model).items()}
    document = _with(document, lambda value: plain.get(value, value))
    for node in _nodes(document):
        if node.get("type") == "LoadImage" and node.get("widgets_values", [None])[0] == "":
            node["widgets_values"][0] = _STAND_IN
    kinds = sorted({node["type"] for node in _nodes(document) if str(node.get("type", "")).startswith("Underlight")})
    return with_needs(call, document, call.say(f"card.{card.id}.name"), call.say("workshop.given.ours", nodes=", ".join(kinds), page=_PAGE, part=card.part) if kinds else "", choice.loads(files(choice.model)) if choice.model else [])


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
    said = "\n\n".join(part for part in (f"**{name}**", nodes, "\n".join((call.say("workshop.given.models"), "", *models)) if models else "") if part)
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


def packed(call: Call, card: OwnCard, by: str, terms: str) -> tuple[dict[str, Any], Cleaner]:
    """A workflow of ComfyUI that opens anywhere, with the card inside. One made of steps is no workflow; its file holds the steps and the own cards that do them."""
    cleaner = Cleaner()
    cards = {id: _bare(shelf.card(id), cleaner) for id in _with_own_steps(card)}
    first = cards[card.id]["card"]["own"]
    first.update({name: said for name, said in (("by", by.strip()), ("terms", terms.strip())) if said})
    first["language"] = call.language
    inside = {"format": 1, "card": card.id, "cards": cards}
    graph = cards[card.id].get("graph")
    if not graph:
        return {MARK: inside}, cleaner
    names = {key: text for key, text in OwnCard.words(card, call.language).items()}
    definitions = needs.installed(call, {node["class_type"] for name, node in graph.items() if name != "_sheet"})
    if missing := sorted({node["class_type"] for name, node in graph.items() if name != "_sheet"} - definitions.keys()):
        raise Trouble("own_card_lacks_nodes", card=card.own["name"], nodes=", ".join(missing[:6]))
    try:
        document = canvas.sheet(graph, described(graph, definitions), lambda key: names.get(canvas.text_of(card.id, key)) or _usual(call.language, canvas.text_of(card.id, key)))
    except canvas.CANNOT_LAY:
        raise Trouble("no_sheet_for_it", card=card.own["name"]) from None
    document["extra"][MARK] = inside
    packs = ", ".join(cards[card.id]["card"]["own"].get("needs", {}).get("packs", ()))
    return with_needs(call, document, first["name"], call.say("workshop.given.packs", packs=packs) if packs else ""), cleaner


def _usual(language: str, key: str) -> str:
    return texts.say(language, key)


def _with_own_steps(card: OwnCard) -> list[str]:
    found = [card.id]
    for id in found:
        found += [step["card"] for step in getattr(shelf.card(id), "steps", ()) if shelf.card(step["card"]).is_own and step["card"] not in found]
    return found


def _bare(card: shelf.Card, cleaner: Cleaner) -> dict[str, Any]:
    """A card without what belongs to the one who made it."""
    folder = Path(card.folder)
    data = json.loads((folder / "card.json").read_text(encoding="utf-8"))
    own = data["own"]
    own.pop("came_with", None)
    for step in own.get("steps", [])[:1]:
        for name in ("idea", "prompt", "added", "written_by"):
            step.pop(name, None)
    file = folder / "graphs" / "graph.json"
    if not file.is_file():
        return {"card": cleaner.value(data)}
    graph = json.loads(file.read_text(encoding="utf-8"))
    bind = graph["_sheet"]["bind"]
    for name, what in {**card.takes, "prompt": "words"}.items():
        for place in bind.get(name, ()) if what in ("picture", "file", "words") else ():
            node, _, port = place.rpartition(".")
            graph[node]["inputs"][port] = "" if what == "words" else f"your-{name.replace('_', '-')}{Path(str(graph[node]['inputs'][port]).partition(' [')[0]).suffix}"
    for node in graph.values():
        if "filename_prefix" in node.get("inputs", {}):
            node["inputs"]["filename_prefix"] = "ComfyUI"
    return {"card": cleaner.value(data), "graph": cleaner.value(graph)}


def read(inside: Any) -> dict[str, Any]:
    """The cards inside a file. What a card may not hold makes the file one we do not take."""
    try:
        if inside["format"] != 1:
            raise Trouble("card_is_newer")
        cards = {_id(id): _checked(one) for id, one in inside["cards"].items()}
        if inside["card"] not in cards or len(json.dumps(cards)) > _LARGEST:
            raise ValueError("no such card")
        return {"card": inside["card"], "cards": cards}
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise Trouble("card_damaged", detail=str(error)[:120]) from None


def _id(id: str) -> str:
    if not re.fullmatch(r"[a-z0-9_]{1,60}", id):
        raise ValueError(f"a card called {id[:40]}")
    return id


def _checked(one: dict[str, Any]) -> dict[str, Any]:
    card, graph = one["card"], one.get("graph")
    own = card["own"]
    if unknown := {*card} - _KEYS | {*own} - _OWN:
        raise ValueError(f"unknown: {', '.join(sorted(unknown))[:80]}")
    if card["envelope"] not in shelf.ENVELOPES or not str(own["name"]).strip() or own["kind"] not in ("workflow", "steps"):
        raise ValueError("no card of a desk")
    if own["kind"] == "workflow":
        if any(not isinstance(node, dict) or not isinstance(node.get("class_type"), str) or not isinstance(node.get("inputs"), dict) for name, node in graph.items() if name != "_sheet"):
            raise ValueError("no graph of ComfyUI")
        for choice in card["choices"]:
            choice["graph"] = "graph.json"
        checked = shelf.from_json({name: value for name, value in card.items() if name != "own"}, Path("."))
        bind = graph["_sheet"]["bind"]
        for name in [*(dial.id for dial in checked.choices[0].dials), *bind]:
            for place in bind[name]:
                node, _, port = place.rpartition(".")
                graph[node]["inputs"][port]
    elif not all(isinstance(step["card"], str) and isinstance(step["settings"], dict) for step in own["steps"]):
        raise ValueError("no steps")
    return one


def told(call: Call, inside: dict[str, Any]) -> dict[str, Any]:
    """What somebody has to know before they take a card in."""
    main = inside["cards"][inside["card"]]
    own = main["card"]["own"]
    graphs = [one["graph"] for one in inside["cards"].values() if one.get("graph")]
    kinds = {node["class_type"] for graph in graphs for name, node in graph.items() if name != "_sheet"}
    definitions = needs.installed(call, kinds)
    models = [model for graph in graphs for model in needs.models({name: node for name, node in graph.items() if name != "_sheet"}, definitions)]
    lacks = [step["card"] for one in inside["cards"].values() for step in [*one["card"]["own"].get("steps", ()), *one["card"]["own"].get("then", ())] if step["card"] not in shelf.cards() and step["card"] not in inside["cards"]]
    return {
        "name": own["name"], "promise": own.get("promise", ""), "by": own.get("by", "") or own.get("from", {}).get("by", ""), "terms": own.get("terms", "") or own.get("from", {}).get("terms", ""), "page": own.get("from", {}).get("page", ""),
        "takes": main["card"].get("takes", {}), "steps": len(own.get("steps", ())) or len(own.get("then", ())) + 1,
        "models": [needs.told(model, call.language) for model in models],
        "missing_nodes": sorted(kinds - definitions.keys()), "missing_cards": lacks,
        "packs": sorted({pack for one in inside["cards"].values() for pack in one["card"]["own"].get("needs", {}).get("packs", ())}),
    }
