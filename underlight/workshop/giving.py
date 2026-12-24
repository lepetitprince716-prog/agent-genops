"""A card as one file for somebody else, and such a file coming in."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from .. import canvas
from ..cards import giving as given_away, shelf
from ..hub import Call, Trouble, texts
from . import needs
from .carried import MARK
from .clean import Cleaner
from .own_card import OwnCard, described

_KEYS = {"id", "envelope", "takes", "gives", "controls", "choices", "own"}
_OWN = {"format", "kind", "name", "promise", "from", "called", "inside", "parts", "stages", "needs", "came_as", "steps", "then", "hidden", "out", "wears", "writing", "stands_in", "by", "terms", "language"}
_LARGEST = 4_000_000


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
    graph = _with_example(graph, card)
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
    return given_away.with_needs(call, document, first["name"], call.say("cards.given.packs", packs=packs) if packs else ""), cleaner


def _with_example(graph: dict[str, Any], card: OwnCard) -> dict[str, Any]:
    """What opens in ComfyUI holds harmless words in the place of the person's own. The card inside it holds none, because a desk asks for them."""
    graph, choice = copy.deepcopy(graph), card.choices[0]
    for place in graph["_sheet"]["bind"].get("prompt", ()):
        node, _, port = place.rpartition(".")
        graph[node]["inputs"][port] = card.example(choice, {})
    return graph


def _usual(language: str, key: str) -> str:
    return texts.say(language, key)


def _with_own_steps(card: OwnCard) -> list[str]:
    found = [card.id]
    for id in found:
        found += [step["card"] for step in getattr(shelf.card(id), "steps", ()) if shelf.card(step["card"]).is_own and step["card"] not in found]
    return found


def later_words(card: OwnCard) -> list[str]:
    """What the person wrote for later steps, also inside the own cards that do them. It goes along."""
    return [f"{step['card']}: {step['prompt']}" for id in _with_own_steps(card) for step in shelf.card(id).steps[1:] if step.get("prompt")]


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
        _no_circle(cards)
        return {"card": inside["card"], "cards": cards}
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise Trouble("card_damaged", detail=str(error)[:120]) from None


def _id(id: str) -> str:
    if not re.fullmatch(r"[a-z0-9_]{1,60}", id):
        raise ValueError(f"a card called {id[:40]}")
    return id


def _steps(own: dict[str, Any]) -> list[dict[str, Any]]:
    return [*own.get("steps", ()), *own.get("then", ())]


def _no_circle(cards: dict[str, dict[str, Any]]) -> None:
    """A card that is a step of itself, straight or over another, would never be done."""
    left = {id: {step["card"] for step in _steps(one["card"]["own"])} for id, one in cards.items()}
    while done := [id for id, needs_first in left.items() if not needs_first & left.keys()]:
        for id in done:
            del left[id]
    if left:
        raise ValueError(f"a step of itself: {', '.join(sorted(left))[:80]}")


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
    elif not own["steps"]:
        raise ValueError("no steps")
    if not all(isinstance(step["card"], str) and isinstance(step["model"], str) and isinstance(step["settings"], dict) for step in _steps(own)):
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
