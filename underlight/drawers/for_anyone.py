from __future__ import annotations

import copy
from collections.abc import Iterator
from typing import Annotated, Any

from ..cards import giving
from ..hub import Answer, Call, Trouble, operation
from . import partners
from .library import library
from .worn import trigger

Node = dict[str, Any]
OURS = "Underlight Sketchiii"
_GAP = 60
_HEIGHT = 110


@operation(doors=("page",))
def for_anyone(call: Call, document: Annotated[dict[str, Any], "A graph as ComfyUI's editor saves it."]) -> Answer:
    """The same graph with ComfyUI's own nodes in place of ours, for people who do not have Underlight. Says which other packs it still needs."""
    if not all(isinstance(graph, dict) and isinstance(graph.get("nodes"), list) for graph in _graphs(document)):
        raise Trouble("wrong_argument", argument="document", wanted="object", given=str(document)[:80])
    document = giving.with_example(copy.deepcopy(document))
    swapped = _Swap(call, document).all()
    known = call.running().get("/object_info")
    inner = {graph.get("id") for graph in (document.get("definitions") or {}).get("subgraphs", ())}
    kinds = {node["type"] for graph in _graphs(document) for node in graph["nodes"]} - inner
    packs = sorted({OURS if kind.startswith("Underlight") else module.split(".")[1] for kind in kinds if (module := (known.get(kind) or {}).get("python_module", "")).startswith("custom_nodes.")})
    return Answer({"document": document, "swapped": swapped, "packs": packs})


def _graphs(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [document, *(document.get("definitions") or {}).get("subgraphs", ())]


class _Swap:
    def __init__(self, call: Call, document: dict[str, Any]) -> None:
        self._call, self._document = call, document
        graphs = _graphs(document)
        self._node = max([0, *(node["id"] for graph in graphs for node in graph["nodes"] if isinstance(node["id"], int))])
        self._link = max([0, *(_id(link) for graph in graphs for link in graph.get("links") or ())])

    def all(self) -> int:
        count = 0
        for graph in _graphs(self._document):
            self._taken = [(*_pair(node.get("pos")), *_pair(node.get("size"))) for node in graph["nodes"]]
            for node in list(graph["nodes"]):
                if swap := {"UnderlightBase": self._base, "UnderlightStyle": self._style, "UnderlightPicture": self._picture, "UnderlightWords": self._bypass}.get(node["type"]):
                    fresh = swap(graph, node)
                    if fresh is not None:
                        at = graph["nodes"].index(node)
                        graph["nodes"][at : at + 1] = fresh
                        count += 1
        for name, value in (("last_node_id", self._node), ("last_link_id", self._link)):
            if name in self._document:
                self._document[name] = value
        for graph in _graphs(self._document)[1:]:
            if isinstance(state := graph.get("state"), dict):
                state |= {"lastNodeId": max(state.get("lastNodeId", 0), self._node), "lastLinkId": max(state.get("lastLinkId", 0), self._link)}
        return count

    def _base(self, graph: dict[str, Any], node: Node) -> list[Node] | None:
        name = _values(node)[0]
        base = library(self._call).find(self._call, "base", name)
        if base is None:
            return None
        found = partners.of(self._call, base)
        made = {}
        for number, (part, one) in enumerate(found.nodes.items()):
            made[part] = self._make(node, one["class_type"], list(one["inputs"].values()), keep_id=number == 0)
        kinds = {"UNETLoader": ["MODEL"], "CLIPLoader": ["CLIP"], "VAELoader": ["VAE"], "CheckpointLoaderSimple": ["MODEL", "CLIP", "VAE"]}
        for part, one in made.items():
            one["outputs"] = [_output(kind) for kind in kinds[one["type"]]]
        first = made["base"]
        first["inputs"] = [{**port, "name": next(iter(found.nodes["base"]["inputs"])), "widget": {"name": next(iter(found.nodes["base"]["inputs"]))}} for port in node.get("inputs") or () if port.get("name") == "base" and port.get("link") is not None]
        for slot, place in enumerate(found.outputs):
            if place:
                self._hand_on(graph, node, slot, made[place[0]], place[1])
        return list(made.values())

    def _style(self, graph: dict[str, Any], node: Node) -> list[Node]:
        name, strength = [*_values(node), 1, 1][:2]
        ports = {port["name"]: port for port in node.get("inputs") or ()}
        clip = (ports.get("clip") or {}).get("link") is not None
        fresh = self._make(node, "LoraLoader" if clip else "LoraLoaderModelOnly", [name, strength, strength] if clip else [name, strength], keep_id=True)
        fresh["inputs"] = [ports["model"], *([ports["clip"]] if clip else [])]
        for ours, theirs in (("style", "lora_name"), ("strength", "strength_model")):
            if (port := ports.get(ours)) and port.get("link") is not None:
                fresh["inputs"].append({**port, "name": theirs, "widget": {"name": theirs}})
        for slot, port in enumerate(fresh["inputs"]):
            self._point(graph, port["link"], fresh["id"], slot)
        fresh["outputs"] = [_output("MODEL"), *([_output("CLIP")] if clip else [])]
        self._hand_on(graph, node, 0, fresh, 0)
        if clip:
            self._hand_on(graph, node, 1, fresh, 1)
        style = library(self._call).find(self._call, "style", name)
        return [fresh, *self._words(graph, node, trigger(style) if style else "")]

    def _picture(self, graph: dict[str, Any], node: Node) -> list[Node]:
        from .gallery import gallery

        name = str(_values(node)[0])
        placed = name if name.endswith("]") else f"{name} [output]"
        fresh = self._make(node, "LoadImage", [placed, "image"], keep_id=True)
        fresh["outputs"] = [_output("IMAGE"), _output("MASK")]
        fresh["inputs"] = [{**port, "name": "image", "widget": {"name": "image"}} for port in node.get("inputs") or () if port.get("name") == "picture" and port.get("link") is not None]
        self._hand_on(graph, node, 0, fresh, 0)
        self._hand_on(graph, node, 1, fresh, 1)
        found = gallery(self._call).find(placed.removesuffix(" [output]"))
        known = found.memory if found else None
        return [fresh, *self._words(graph, node, known.words or known.idea if known else "")]

    def _bypass(self, graph: dict[str, Any], node: Node) -> list[Node] | None:
        """A node that only hands on what it gets: whoever listened to it listens to its source."""
        came = next((port["link"] for port in node.get("inputs") or () if port.get("link") is not None), None)
        source = next((link for link in _links(graph) if _id(link) == came), None)
        if source is None:
            return None
        start, slot = (source["origin_id"], source["origin_slot"]) if isinstance(source, dict) else source[1:3]
        leads = set(node["outputs"][0].get("links") or ())
        for link in _links(graph):
            if _id(link) in leads:
                _begin(link, start, slot)
        graph["links"] = [link for link in _links(graph) if _id(link) != came]
        origin = next((other["outputs"][slot] for other in graph["nodes"] if other["id"] == start), None)
        outer = origin or next((port for number, port in enumerate(graph.get("inputs") or ()) if number == slot and start == -10), None)
        name = "links" if origin else "linkIds"
        if outer is not None:
            outer[name] = [*(id for id in outer.get(name) or () if id != came), *sorted(leads)]
        return []

    def _words(self, graph: dict[str, Any], node: Node, words: str) -> list[Node]:
        """Our nodes hand on words as their last output. A text node says them when something listens."""
        if len(node.get("outputs") or ()) < 3 or not node["outputs"][2].get("links"):
            return []
        said = self._make(node, "PrimitiveStringMultiline", [words], keep_id=False)
        said["outputs"] = [_output("STRING")]
        self._hand_on(graph, node, 2, said, 0)
        return [said]

    def _make(self, node: Node, kind: str, values: list[Any], keep_id: bool) -> Node:
        if not keep_id:
            self._node += 1
        x, y = _pair(node.get("pos"))
        width, _ = _pair(node.get("size"))
        if not keep_id:
            y = self._free_below(x, y, width)
        return {
            "id": node["id"] if keep_id else self._node, "type": kind, "pos": [x, y], "size": [width, _HEIGHT], "flags": {}, "order": node.get("order", 0),
            "mode": node.get("mode", 0), "inputs": [], "outputs": [], "properties": {"Node name for S&R": kind}, "widgets_values": values,
        }

    def _free_below(self, x: float, y: float, width: float) -> float:
        """The next place in this column where no node lies yet, its title bar included."""
        while below := [top + tall for left, top, wide, tall in self._taken if left < x + width and x < left + wide and top < y + _HEIGHT + _GAP and y < top + tall + _GAP]:
            y = max(below) + _GAP
        self._taken.append((x, y, width, _HEIGHT))
        return y

    def _hand_on(self, graph: dict[str, Any], node: Node, slot: int, fresh: Node, to: int) -> None:
        """Everything that listened to `slot` of the old node listens to `to` of the new one."""
        outputs = node.get("outputs") or ()
        links = list(outputs[slot].get("links") or ()) if slot < len(outputs) else []
        fresh["outputs"][to]["links"] = links
        for link in _links(graph):
            if _id(link) in links:
                _begin(link, fresh["id"], to)

    def _point(self, graph: dict[str, Any], wanted: int, node: int, slot: int) -> None:
        for link in _links(graph):
            if isinstance(link, dict) and link["id"] == wanted:
                link |= {"target_id": node, "target_slot": slot}
            elif isinstance(link, list) and link[0] == wanted:
                link[3:5] = [node, slot]


def _links(graph: dict[str, Any]) -> Iterator[Any]:
    yield from graph.get("links") or ()


def _id(link: Any) -> int:
    return link["id"] if isinstance(link, dict) else link[0]


def _begin(link: Any, node: Any, slot: int) -> None:
    if isinstance(link, dict):
        link |= {"origin_id": node, "origin_slot": slot}
    else:
        link[1:3] = [node, slot]


def _output(kind: str) -> dict[str, Any]:
    return {"name": kind, "type": kind, "links": []}


def _values(node: Node) -> list[Any]:
    values = node.get("widgets_values") or [""]
    return list(values.values()) if isinstance(values, dict) else values


def _pair(value: Any) -> tuple[float, float]:
    """The editor writes a pair as a list, or as an object with the keys "0" and "1"."""
    if isinstance(value, dict):
        return float(value.get("0", 0)), float(value.get("1", 0))
    return (float(value[0]), float(value[1])) if value else (0.0, 0.0)
