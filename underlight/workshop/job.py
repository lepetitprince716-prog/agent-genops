"""What ComfyUI would run for a workflow somebody saved, without opening it in the editor."""
from __future__ import annotations

import copy
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from ..canvas import HOST_VALUES, Canvas, NodeDefs, NodeMode, ResolveError, WidgetKind, canvas_to_prompt, flatten_subgraphs, subgraph_definitions, widget_layout
from ..hub import Trouble
from . import grouped

Graph = dict[str, dict[str, Any]]
Document = dict[str, Any]

_DEEPEST = 12
_MOST_NODES = 10_000
_TOLD = "told"
_UNKNOWN = ...
_NOTES = {"Note", "MarkdownNote"}
_SET = {"SetNode", "easy setNode"}
_GET = {"GetNode", "easy getNode"}
_PASSES = {"Reroute (rgthree)": "Reroute"}
_ONLY_SEEN = {
    "Fast Groups Muter (rgthree)", "Fast Groups Bypasser (rgthree)", "Fast Muter (rgthree)", "Fast Bypasser (rgthree)", "Fast Actions Button (rgthree)",
    "Mute / Bypass Repeater (rgthree)", "Mute / Bypass Relay (rgthree)", "Random Unmuter (rgthree)", "Node Collector (rgthree)", "Bookmark (rgthree)", "Label (rgthree)",
}
"""Nodes that exist in the editor only. What they switch is written down in the other nodes."""
_JOINS_UNSEEN = {"Anything Everywhere", "Anything Everywhere3", "Anything Everywhere?", "Prompts Everywhere", "Seed Everywhere", "Simple String"}
"""Their wires are drawn by the editor when it queues, and stand in no file."""


_SHOWN_ONLY = {"videopreview", "choose video to upload", "choose image to upload", "choose audio to upload"}


@dataclass(frozen=True)
class Read:
    """`graph` is what runs, as far as it can be told: `strangers` are nodes this ComfyUI does not know, and their settings stay unknown.
    `doubtful` are parts whose settings a script of their pack keeps in an order nobody else knows, or whose wires stand in no file."""

    graph: Graph
    flat: Document
    strangers: tuple[str, ...] = ()
    doubtful: tuple[str, ...] = ()
    rolls: tuple[str, ...] = ()
    """The seeds, as `part.input`, for which the editor takes a new number after each run."""


def read(document: Document, definitions: dict[str, Any]) -> Read:
    try:
        return _read(document, definitions)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as error:
        raise Trouble("workflow_damaged", detail=f"{type(error).__name__}: {error}"[:300]) from None


def _read(document: Document, definitions: dict[str, Any]) -> Read:
    # Sheets and group nodes inside one another multiply: a small file can stand for more nodes than any computer holds.
    if _unfolds_to(document) > _MOST_NODES:
        raise Trouble("workflow_too_large", most=_MOST_NODES)
    kinds = _kinds(document) | grouped.kinds(document)
    defs = NodeDefs.load(object_info={name: definitions[name] for name in sorted(kinds & definitions.keys())}, only=kinds)
    flat = _without_editor_nodes(_flattened(grouped.unfolded(document, defs), defs))
    alive = [node for node in flat["nodes"] if node.get("mode", 0) not in (NodeMode.NEVER, NodeMode.BYPASS)]
    strangers = tuple(sorted({node["type"] for node in alive if defs.get(node["type"]) is None or (node["type"] not in definitions and not defs.get(node["type"]).virtual)}))
    doubtful = tuple(node_id for node in alive if (node_id := str(node["id"])) and (node["type"] in _JOINS_UNSEEN or _UNKNOWN in node.get(_TOLD, {}).values() or _out_of_step(node, defs)))
    for node in flat["nodes"]:
        node.update({HOST_VALUES: {name: value for name, value in node[HOST_VALUES].items() if value is not _UNKNOWN}} if HOST_VALUES in node else {})
    try:
        graph = canvas_to_prompt(Canvas(copy.deepcopy(flat)), defs, widget_layout=widget_layout, named_restore=True)
    except ResolveError:
        graph = {}
    for node in alive:
        if str(node["id"]) in graph:
            inputs = graph[str(node["id"])]["inputs"]
            inputs.update({name: value for name, value in _by_name(node).items() if not isinstance(inputs.get(name), list)})
            inputs.update({name: value for name, value in node.get(_TOLD, {}).items() if name not in inputs and value is not _UNKNOWN})
    return Read({name: {"class_type": node["class_type"], "inputs": node["inputs"], "_meta": node["_meta"]} for name, node in graph.items()}, flat, strangers, doubtful, tuple(_rolling(alive, defs)))


def _unfolds_to(document: Document) -> int:
    """How many nodes it is once every sheet and group node is laid out, counted without laying any out."""
    inside = {sheet["id"]: sheet.get("nodes") or [] for sheet in (document.get("definitions") or {}).get("subgraphs") or [] if sheet.get("id")}
    inside |= grouped.inside(document)

    @lru_cache(maxsize=None)
    def count(kind: str, deep: int) -> int:
        return max(1, sum(count(node["type"], deep + 1) for node in inside[kind])) if kind in inside and deep < _DEEPEST else 1

    return sum(count(node["type"], 0) for node in document["nodes"])


def _rolling(alive: list[dict[str, Any]], defs: NodeDefs) -> Iterator[str]:
    for node in alive:
        nodedef, values = defs.get(node["type"]), node.get("widgets_values")
        if nodedef is None or nodedef.virtual or not isinstance(values, list):
            continue
        layout = widget_layout(nodedef, values)
        for widget, follows, how in zip(layout, layout[1:], values[1:]):
            if follows.kind is WidgetKind.CONTROL and how != "fixed":
                yield f"{node['id']}.{widget.name}"


def in_use(graph: Graph, definitions: dict[str, Any]) -> Graph:
    """Only what something that saves or shows hangs on: ComfyUI leaves the rest alone too."""
    wanted: set[str] = set()
    waiting = [name for name, node in graph.items() if definitions.get(node["class_type"], {}).get("output_node")]
    while waiting:
        name = waiting.pop()
        if name in graph and name not in wanted:
            wanted.add(name)
            waiting += sources(graph[name])
    return {name: node for name, node in graph.items() if name in wanted}


def sources(node: dict[str, Any]) -> list[str]:
    return [value[0] for value in node["inputs"].values() if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)]


def _kinds(document: Document) -> set[str]:
    levels = [document, *((document.get("definitions") or {}).get("subgraphs") or [])]
    return {node["type"] for level in levels for node in level.get("nodes") or []}


def _flattened(document: Document, defs: NodeDefs) -> Document:
    """The sheets inside a sheet, laid out on one level. A part keeps the number it runs under, such as 5:12:7."""
    document = copy.deepcopy(document)
    for sheet in (document, *((kept := document.get("definitions") or {}).get("subgraphs") or [])):
        sheet["links"] = [*_named_wires(sheet)]
    canvas = Canvas(document)
    for _ in range(_DEEPEST):
        inside = subgraph_definitions(canvas)
        if not any(node.type in inside and node.mode == NodeMode.ALWAYS for node in canvas.nodes):
            break
        _in_order(canvas.raw, inside, defs)
        said = _said_to_wires(canvas.raw, inside)
        raw = flatten_subgraphs(canvas, max_depth=_DEEPEST).raw
        for node in raw["nodes"]:
            if node["type"] in inside and HOST_VALUES in node:
                _hand_down(node)
            elif told := said.get(str(node["id"])):
                node[_TOLD] = told
        canvas = Canvas({**raw, "definitions": kept})
    return {**canvas.raw, "definitions": {}}


def _named_wires(sheet: Document) -> Iterator[Any]:
    """The wires that a part, or the end of a sheet, names in one of its places. Files also keep some that were pulled out long ago; the editor goes by the names, and so does the place a wire ends on."""
    nodes = sheet.get("nodes") or []
    there = {-10, *(node["id"] for node in nodes)}
    ends = {(node["id"], slot.get("link")): place for node in nodes for place, slot in enumerate(node.get("inputs") or [])}
    ends |= {(-20, number): place for place, slot in enumerate(sheet.get("outputs") or []) for number in slot.get("linkIds") or []}
    for link in sheet.get("links") or []:
        number, origin, target = (link["id"], link["origin_id"], link["target_id"]) if isinstance(link, dict) else (link[0], link[1], link[3])
        if origin in there and (place := ends.get((target, number))) is not None:
            yield {**link, "target_slot": place} if isinstance(link, dict) else [*link[:4], place, *link[5:]]


def _in_order(raw: Document, inside: dict[str, Any], defs: NodeDefs) -> None:
    """A sheet may list its inputs in another order than its inside does, or leave some out. The editor goes by their names,
    and keeps one value for each input that ends on a setting, in the order of the inside."""
    for node in raw["nodes"]:
        if node["type"] not in inside:
            continue
        its = inside[node["type"]]
        names, settings = [each["name"] for each in its.get("inputs") or []], _settings(its)
        slots = {slot["name"]: (place, slot) for place, slot in enumerate(node.get("inputs") or [])}
        node["inputs"] = [
            {"name": name, "type": "*", **(slots[name][1] if name in slots else {"link": None}), "widget": {"name": name} if index in settings else None}
            for index, name in enumerate(names)
        ]
        node["widgets_values"] = _shown(node, its, sorted(settings), names, inside, defs)
        moved = {slots[name][0]: index for index, name in enumerate(names) if name in slots}
        for link in raw["links"]:
            if link[3] == node["id"]:
                link[4] = moved.get(link[4], len(names))


def _shown(host: dict[str, Any], sheet: dict[str, Any], settings: list[int], names: list[str], inside: dict[str, Any], defs: NodeDefs) -> list[Any]:
    """What a sheet shows for each of its settings: its own value by name or by place, or that of the part the setting belongs to. Older files keep it there."""
    named, placed = host.get("widgets_values_named") or {}, host.get("widgets_values")
    placed = placed if isinstance(placed, list) and len(placed) == len(settings) else []
    values = []
    for turn, index in enumerate(settings):
        name = names[index]
        values.append(named[name] if name in named else placed[turn] if placed else _own_value(sheet, index, inside, defs))
    return values


def _own_value(sheet: dict[str, Any], index: int, inside: dict[str, Any], defs: NodeDefs) -> Any:
    nodes = {node["id"]: node for node in sheet["nodes"]}
    for link in sheet["links"]:
        node = nodes.get(link["target_id"]) if link["origin_id"] == -10 and link["origin_slot"] == index else None
        slot = (node.get("inputs") or [])[link["target_slot"]] if node else {}
        if not node or not slot.get("widget"):
            continue
        name, named, values = slot["widget"]["name"], node.get("widgets_values_named") or {}, node.get("widgets_values")
        if name in named:
            return named[name]
        if isinstance(values, dict):
            return values.get(name, _UNKNOWN)
        nodedef = defs.get(node["type"])
        if nodedef is not None and isinstance(values, list):
            place = next((place for place, widget in enumerate(widget_layout(nodedef, values)) if widget.name == name), len(values))
            return values[place] if place < len(values) else _UNKNOWN
    return _UNKNOWN


def _settings(sheet: dict[str, Any]) -> set[int]:
    """Which inputs of a sheet end on a setting."""
    nodes = {node["id"]: node for node in sheet.get("nodes") or []}
    ends = [(link["origin_slot"], (nodes[link["target_id"]].get("inputs") or [])[link["target_slot"]:][:1]) for link in sheet.get("links") or [] if link["origin_id"] == -10 and link["target_id"] in nodes]
    return {index for index, slot in ends if slot and slot[0].get("widget")}


def _said_to_wires(raw: Document, inside: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """A setting on a sheet may end on a setting and on a plain wire. The wire then carries the value itself."""
    found: dict[str, dict[str, Any]] = {}
    for host in raw["nodes"]:
        sheet = inside.get(host["type"])
        if not sheet:
            continue
        shown = [index for index, slot in enumerate(host["inputs"]) if slot.get("widget")]
        values = {index: value for index, value in zip(shown, host["widgets_values"]) if host["inputs"][index].get("link") is None}
        nodes = {node["id"]: node for node in sheet["nodes"]}
        for link in sheet["links"]:
            if link["origin_id"] == -10 and link["origin_slot"] in values and link["target_id"] in nodes:
                target = nodes[link["target_id"]]
                slot = target["inputs"][link["target_slot"]]
                if not slot.get("widget") and target["type"] not in inside:
                    found.setdefault(f"{host['id']}:{target['id']}", {})[slot["name"]] = values[link["origin_slot"]]
    return found


def _hand_down(host: dict[str, Any]) -> None:
    """A sheet inside a sheet shows a setting that was set further out."""
    given, shown = host.pop(HOST_VALUES), [slot["widget"]["name"] for slot in host.get("inputs") or [] if slot.get("widget")]
    given = {name: value for name, value in given.items() if value is not _UNKNOWN}
    host["widgets_values"], host["widgets_values_named"] = [given.get(name, _UNKNOWN) for name in shown], {**(host.get("widgets_values_named") or {}), **given}


def _without_editor_nodes(flat: Document) -> Document:
    nodes, links = flat["nodes"], {link[0]: link for link in flat["links"]}
    fed_by = {name: links.get(node["inputs"][0].get("link")) for node in nodes if node["type"] in _SET and node.get("inputs") and (name := _name_of(node))}
    gone = {node["id"] for node in nodes if node["type"] in _ONLY_SEEN | _SET | _GET | _NOTES}
    getters = {node["id"]: _name_of(node) for node in nodes if node["type"] in _GET}

    def start(link: list[Any] | None, seen: frozenset[str] = frozenset()) -> list[Any] | None:
        """Where a wire truly begins that comes out of a node with a name."""
        while link and link[1] in getters:
            name = getters[link[1]]
            if name in seen:
                return None
            seen |= {name}
            link = fed_by.get(name)
        return link

    kept = {}
    for number, link in links.items():
        source = start(link)
        if source and source[1] not in gone and link[3] not in gone:
            kept[number] = [number, source[1], source[2], *link[3:]]
    for node in nodes:
        node["type"] = _PASSES.get(node["type"], node["type"])
        for slot in node.get("inputs") or []:
            slot["link"] = slot.get("link") if slot.get("link") in kept else None
        for index, slot in enumerate(node.get("outputs") or []):
            slot["links"] = [number for number, link in kept.items() if link[1] == node["id"] and link[2] == index]
    return {**flat, "nodes": [node for node in nodes if node["id"] not in gone], "links": list(kept.values())}


def _by_name(node: dict[str, Any]) -> dict[str, Any]:
    """Settings that only a script knows: some packs write their names into the file, and the lists one fills in oneself count up."""
    values = node.get("widgets_values")
    if isinstance(values, dict):
        return {name: value for name, value in values.items() if name not in _SHOWN_ONLY}
    if node["type"] == "CustomCombo" and isinstance(values, list):
        return dict(zip(["choice", "index", *(f"option{number}" for number in range(1, len(values)))], values))
    return {}


def _name_of(node: dict[str, Any]) -> str:
    values = node.get("widgets_values")
    return str(next(iter(values.values() if isinstance(values, dict) else values or []), ""))


def _out_of_step(node: dict[str, Any], defs: NodeDefs) -> bool:
    """More settings in the file than the node of another pack has: a script of that pack adds some, and only the editor knows which is which.
    Fewer are no riddle: the file is older than the setting, and the editor fills in what the node says."""
    nodedef, values = defs.get(node["type"]), node.get("widgets_values")
    if nodedef is None or nodedef.virtual or not isinstance(values, list) or _by_name(node) or not nodedef.python_module.startswith("custom_nodes"):
        return False
    return len(widget_layout(nodedef, values)) < len(values)
