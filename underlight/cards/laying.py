from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from .. import canvas
from ..hub import Call
from .sizes import SIZES
from .shelf import Card, Choice
from .takes import Taken

_PICTURE_HEIGHT = 640
_AROUND = (20, 120)


@dataclass(frozen=True)
class Laid:
    """One version as ComfyUI runs it and as its editor shows it. Both name every node alike, so all doors run the same."""

    graph: dict[str, Any]
    document: dict[str, Any]

    def of(self, sheet: str, version: str) -> dict[str, Any]:
        """The document with a note of the version it shows, so that a run from the editor finds its way back."""
        self.document["extra"]["underlight"] |= {"sheet": sheet, "version": version}
        return self.document


def lay(call: Call, card: Card, choice: Choice, prompt: str, settings: dict[str, Any], taken: Taken = Taken(), shown: dict[str, str] | None = None) -> Laid:
    paced = choice.at(settings.get("pace", ""))
    graph = {"_sheet": _with_room(card.recipe(paced), settings), **card.graph(paced, {"prompt": prompt, **card.bound(settings), **taken.values})}
    document = canvas.sheet(graph, _definitions(call, graph), lambda key: call.say(f"card.{card.id}.{key}"), shown)
    document["extra"]["underlight"] |= {"card": card.id, "choice": choice.id, "settings": {**taken.kept, **settings}, "language": call.language}
    document["extra"]["workflowRendererVersion"] = "Vue-corrected"
    return Laid(_as_it_runs(graph, document), document)


def _with_room(recipe: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """The result card takes the shape of the picture, so no empty border is left around it."""
    width, height = SIZES.get(settings.get("shape", ""), (0, 0))
    if not width:
        return recipe
    room = [round(_PICTURE_HEIGHT * width / height) + _AROUND[0], _PICTURE_HEIGHT + _AROUND[1]]
    cards = {name: {**card, "size": room} if card.get("picture") else card for name, card in recipe.get("cards", {}).items()}
    return {**recipe, "cards": cards}


def _definitions(call: Call, graph: dict[str, Any]) -> dict[str, Any]:
    """Asked anew every time: the lists in them name the model files, and those come and go."""
    kinds = sorted({node["class_type"] for name, node in graph.items() if name != "_sheet"})
    return {name: entry for kind in kinds for name, entry in call.running().get(f"/object_info/{quote(kind)}").items()}


def _as_it_runs(graph: dict[str, Any], document: dict[str, Any]) -> dict[str, Any]:
    running = {name: id for id, name in document["extra"]["underlight"]["parts"].items()}
    titles = {node["properties"].get("underlight"): node.get("title") for node in _every_node(document)}

    def value(given: Any) -> Any:
        linked = isinstance(given, list) and len(given) == 2 and given[0] in running
        return [running[given[0]], given[1]] if linked else given

    return {
        id: {"inputs": {name: value(given) for name, given in graph[part]["inputs"].items()}, "class_type": graph[part]["class_type"], "_meta": {"title": titles[part]}}
        for part, id in running.items()
    }


def _every_node(document: dict[str, Any]) -> list[dict[str, Any]]:
    inside = [node for subgraph in document["definitions"]["subgraphs"] for node in subgraph["nodes"]]
    return [node for node in [*inside, *document["nodes"]] if "underlight" in node["properties"]]
