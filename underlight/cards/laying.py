from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import Any
from unicodedata import east_asian_width
from urllib.parse import quote

from .. import canvas
from ..hub import Call, Handed, Repair, Trouble, sheets
from ..machine import Unknown, comfyui_version
from . import beginning
from .shelf import Card, Choice
from .takes import Taken

_PICTURE_HEIGHT = 640
_AROUND = (20, 120)
_LINE = 23.1
_AROUND_WORDS = 130
_WORDS = (100, 480)
_CONTROL = 40
_OURS = ("Underlight", "MOSS")

packs = Handed("packs")


@dataclass(frozen=True)
class Laid:
    """One version as ComfyUI runs it and as its editor shows it. Both name every node alike, so all doors run the same.
    A card of the person's own may hold a graph that runs and that no sheet can show. It has no document."""

    graph: dict[str, Any]
    document: dict[str, Any] | None

    def node(self, part: str) -> str:
        """The number under which a part runs."""
        return next(id for id, name in self.document["extra"]["underlight"]["parts"].items() if name == part)

    def of(self, sheet: str, version: sheets.Version) -> dict[str, Any] | None:
        """The document with a note of the version it shows, so that a run from the editor finds its way back, and of who wrote its words."""
        if self.document is None:
            return None
        self.document["extra"]["underlight"] |= {"sheet": sheet, "version": version.id, "idea": version.idea, "prompt": version.prompt, "written_by": version.written_by, "wrote": version.wrote, "older": None}
        return self.document


def lay(call: Call, card: Card, choice: Choice, prompt: str, settings: dict[str, Any], taken: Taken = Taken(), shown: dict[str, str] | None = None, outside: tuple[str, ...] | None = None) -> Laid:
    """`outside` names the values that lie on the sheet to be turned, in this order, instead of those the card brings."""
    graph = card.in_comfy(call, choice, card.graph(choice, {"prompt": prompt or card.own_words(choice), **settings, **taken.values}))
    size = taken.size if all(taken.size) else (settings.get("width", 0), settings.get("height", 0))
    graph = {"_sheet": _with_room(beginning.laid_out(_laid_out(card, choice, outside, settings), graph), prompt, size), **graph}
    definitions = card.described(graph, _definitions(call, graph))
    try:
        document = canvas.sheet(graph, definitions, lambda key: call.say(canvas.text_of(card.id, key)), shown)
    except canvas.CANNOT_LAY:
        if not card.is_own:
            raise
        return Laid(in_order({name: {**node, "_meta": {"title": definitions[node["class_type"]].get("display_name") or name}} for name, node in graph.items() if name != "_sheet"}), None)
    document["extra"]["underlight"] |= {"card": card.id, "choice": choice.id, "settings": {**taken.kept, **settings}, "language": call.language}
    document["extra"]["workflowRendererVersion"] = "Vue-corrected"
    return Laid(_as_it_runs(graph, document, definitions), document)


def _laid_out(card: Card, choice: Choice, outside: tuple[str, ...] | None, settings: dict[str, Any]) -> dict[str, Any]:
    recipe = card.recipe(choice)
    if idle := {control.id for control in card.own_controls(choice) if not control.acts(settings)}:
        recipe = {**recipe, "cards": {name: {**its, "show": [shown for shown in its["show"] if shown["control"] not in idle]} if its.get("show") else its for name, its in recipe["cards"].items()}}
    if outside is None:
        return recipe
    turned = {dial.id for dial in choice.dials} | {control.id for control in card.own_controls() if control.kind in ("number", "seed")}

    def parts(its: dict[str, Any]) -> set[str]:
        return {*its.get("parts", ())}.union(*(parts(inner) for inner in its.get("inside", {}).values()))

    def fitted(its: dict[str, Any]) -> dict[str, Any]:
        if not its.get("show"):
            return its
        labels = {shown["control"]: shown for shown in its["show"]}
        mine = [name for name in outside if name in labels or name in turned and recipe["bind"].get(name, [""])[0].split(".")[0] in parts(its)]
        return {**its, "show": [*(shown for name, shown in labels.items() if name not in turned), *(labels.get(name) or {"control": name, "label": "seed" if name == "seed" else f"dial.{name}"} for name in mine)]}

    return {**recipe, "cards": {name: fitted(its) for name, its in recipe.get("cards", {}).items()}}


def _with_room(recipe: dict[str, Any], prompt: str, size: tuple[int, int]) -> dict[str, Any]:
    """The card with the words is as high as the words and its other controls need, and the result card has the shape of the picture."""
    width, height = size

    def fitted(card: dict[str, Any]) -> dict[str, Any]:
        if card.get("picture") and width:
            return {**card, "size": [round(_PICTURE_HEIGHT * width / height) + _AROUND[0], _PICTURE_HEIGHT + _AROUND[1]]}
        others = [shown["control"] for shown in card.get("show", ()) if shown["control"] != "prompt"]
        if len(others) < len(card.get("show", ())):
            wide = card["size"][0]
            words = min(max(_LINE * _lines(prompt, wide - 50), _WORDS[0]), _WORDS[1])
            return {**card, "size": [wide, _AROUND_WORDS + words + _CONTROL * len(others)]}
        return card

    return {**recipe, "cards": {name: fitted(card) for name, card in recipe.get("cards", {}).items()}}


def _lines(words: str, wide: float) -> int:
    """How many lines the words take. A letter of Chinese, Japanese or Korean is twice as wide as a Latin one."""
    return sum(max(1, ceil(sum(14 if east_asian_width(letter) in "WF" else 7.4 for letter in line) / wide)) for line in words.split("\n"))


def _definitions(call: Call, graph: dict[str, Any]) -> dict[str, Any]:
    """Asked anew every time: the lists in them name the model files, and those come and go."""
    kinds = sorted({node["class_type"] for name, node in graph.items() if name != "_sheet"})
    found = {name: entry for kind in kinds for name, entry in call.running().get(f"/object_info/{quote(kind)}").items()}
    # A node of ours that is not there is no question of ComfyUI's age.
    if lacks := [kind for kind in kinds if kind not in found and not kind.startswith(_OURS)]:
        if pack := packs and next((offer for offer in packs.on_offer().values() if {*lacks} & {*offer.nodes}), None):
            raise Trouble("pack_missing", Repair("add_pack", {"pack": pack.id}), pack=pack.name, size=packs.size_of(call, pack))
        version = comfyui_version(call.places.comfy)
        raise Trouble("comfyui_lacks", node=", ".join(lacks), version="?" if isinstance(version, Unknown) else version)
    return found


def _as_it_runs(graph: dict[str, Any], document: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any]:
    running = {name: id for id, name in document["extra"]["underlight"]["parts"].items()}
    titles = {running[name]: node.get("title") or definitions[node["type"]].get("display_name") or node["type"] for name, node in _parts(document) if name in running}

    def value(given: Any) -> Any:
        """A whole number stays whole on its way through a browser: 1.0 comes back as 1."""
        if isinstance(given, float) and given.is_integer():
            return int(given)
        linked = isinstance(given, list) and len(given) == 2 and given[0] in running
        return [running[given[0]], given[1]] if linked else given

    return in_order({
        id: {"inputs": {name: value(given) for name, given in graph[part]["inputs"].items()}, "class_type": graph[part]["class_type"], "_meta": {"title": titles[id]}}
        for part, id in running.items()
    })


def in_order(graph: dict[str, Any]) -> dict[str, Any]:
    """One order for what the editor sends and what we build, so that the same sheet is the same bytes from every door."""
    return {id: {**graph[id], "inputs": dict(sorted(graph[id]["inputs"].items()))} for id in sorted(graph)}


def _parts(document: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Every node that computes something, with its name. A closed card is no such node, though it may share a part's name."""
    closed = {subgraph["id"] for subgraph in document["definitions"]["subgraphs"]}
    inside = [node for subgraph in document["definitions"]["subgraphs"] for node in subgraph["nodes"]]
    return [(node["properties"]["underlight"], node) for node in [*inside, *(node for node in document["nodes"] if node["type"] not in closed)]]
