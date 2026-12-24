from __future__ import annotations

import copy
from typing import Any

from . import definitions as known
from .cwc.nodedefs.derive import export_widgets, widget_layout
from .cwc.nodedefs.registry import NodeDefs
from .cwc.prompt.dynamic import dynamic_widgets, process
from .cwc.prompt.model import wrap_widget_value
from .fold import Say, fold
from .reading import CardPath, Reading
from .recipe import FORMAT, read
from .sheet import MARK

# These the new sheet decides. Everything else on a node, its place and its colour for example, is the person's.
_OURS = {"id", "type", "inputs", "outputs", "widgets_values", "widgets_values_named", "title", "properties", "order"}


def rebuild(document: dict[str, Any], definitions: dict[str, Any], say: Say) -> dict[str, Any] | None:
    """Lay a saved sheet again for the ComfyUI that opens it, in the words of `say`.

    What the person set, moved, renamed or added beside the cards stays. None means that the document is not ours or that
    somebody rewired it by hand, and is best left as it is. `say` raises KeyError for words it does not know; then the
    words in the file are used.
    """
    mark = (document.get("extra") or {}).get(MARK) or {}
    if mark.get("format") != FORMAT or "wiring" not in mark or _has_reroutes(document):
        return None
    defs = known.of_types(definitions, _types(document))
    old = Reading(document, defs)
    if old.wiring() != mark["wiring"] or any(node["type"] not in definitions for node in old.parts.values()):
        return None
    graph, moved = as_a_graph(old, defs, definitions)
    recipe, inner_ids = read(graph, mark["recipe"]), {path: host["type"] for path, host in old.hosts.items()}
    said = mark.get("said", {})

    def speak(key: str) -> str:
        try:
            return say(key)
        except KeyError:
            return said.get(key, key)

    before, _ = fold(graph, recipe, defs, lambda key: said.get(key, key), document["id"], inner_ids)
    fresh, parts = fold(graph, recipe, defs, speak, document["id"], inner_ids)
    then, now = Reading(before, defs), Reading(fresh, defs)
    if _ports(old) != _ports(then):
        return None
    for name, node in now.parts.items():
        _keep(node, old.parts[name], then.parts[name])
        _keep_settings(node, name, old, defs, moved)
    for path, host in now.hosts.items():
        theirs = old.hosts[path]  # the editor writes no title when it is the name of the card's inside
        _keep(host, {"title": old.inside[theirs["type"]]["name"], **theirs}, then.hosts[path])
        now.inside[host["type"]]["name"] = host["title"]
        now.inside[host["type"]] |= {key: value for key in ("groups", "inputNode", "outputNode") if (value := old.inside[theirs["type"]].get(key))}
    added = [copy.deepcopy(each["node"]) for each in old.strangers]
    taken = {node["id"] for node in fresh["nodes"]} | {node["id"] for each in fresh["definitions"]["subgraphs"] for node in each["nodes"]}
    for node in added:
        if node["id"] in taken:
            node["id"] = max(taken) + 1
        taken.add(node["id"])
    fresh["nodes"] += added
    fresh["last_node_id"] = max(taken)
    fresh["groups"] = document.get("groups") or []
    fresh["extra"] = {**(document.get("extra") or {}), MARK: {**mark, "parts": parts, "said": {key: speak(key) for key in said}}}
    return fresh


def as_a_graph(reading: Reading, defs: NodeDefs, definitions: dict[str, Any]) -> tuple[dict[str, Any], dict[tuple[str, str], str]]:
    """The flat graph a document runs, by the names of its parts, and the files that lie elsewhere on this computer."""
    moved: dict[tuple[str, str], str] = {}
    return {name: {"class_type": node["type"], "inputs": _inputs(name, reading, defs, definitions, moved)} for name, node in reading.parts.items()}, moved


def _types(document: dict[str, Any]) -> set[str]:
    return {node["type"] for nodes in [document["nodes"], *(each["nodes"] for each in (document.get("definitions") or {}).get("subgraphs", []))] for node in nodes}


def _has_reroutes(document: dict[str, Any]) -> bool:
    return bool((document.get("extra") or {}).get("reroutes")) or any(each.get("reroutes") for each in (document.get("definitions") or {}).get("subgraphs", []))


def _ports(reading: Reading) -> dict[CardPath, Any]:
    """What each card offers on its outside. Somebody may have put another setting there."""
    return {path: ([slot["name"] for slot in host["inputs"]], [slot["name"] for slot in host["outputs"]]) for path, host in reading.hosts.items()}


def _inputs(name: str, old: Reading, defs: NodeDefs, definitions: dict[str, Any], moved: dict[tuple[str, str], str]) -> dict[str, Any]:
    node, values, outside = old.parts[name], old.values(name), old.set_outside(name)
    nodedef = defs.get(node["type"])
    layout = widget_layout(nodedef, values)
    dynamic = dynamic_widgets(nodedef, layout)
    inputs: dict[str, Any] = {}
    for widget, place in export_widgets(nodedef, values, layout):
        if not widget.to_prompt or (place is not None and widget.name not in values):
            continue
        value = values[widget.name] if place is not None else widget.default  # no file keeps the second kind
        if widget.name in dynamic and widget.name not in outside and isinstance(value, str):
            value = process(value).text
        here = _here(value, _choices(definitions[node["type"]], widget.name))
        if here != value:
            moved[name, widget.name] = here
        inputs[widget.name] = wrap_widget_value(here, widget.wrapped_as)
    return {**inputs, **{slot: [*source] for (part, slot), source in old.wires.items() if part == name}}


def _choices(definition: dict[str, Any], name: str) -> list[Any]:
    for group in definition["input"].values():
        if name in group:
            kind = group[name][0]
            return kind if isinstance(kind, list) else (group[name][1].get("options") or [] if len(group[name]) > 1 else [])
    return []


def _here(value: Any, choices: list[Any]) -> Any:
    """The same file where this computer keeps it: people sort their models into folders of their own."""
    if not isinstance(value, str) or not choices or value in choices:
        return value
    same = [choice for choice in choices if isinstance(choice, str) and _file(choice) == _file(value)]
    return same[0] if len(same) == 1 else value


def _file(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1].lower()


def _keep(node: dict[str, Any], old: dict[str, Any], then: dict[str, Any]) -> None:
    """Carry over what the person did to a node. A name we gave is said again in the new language, a name they gave stays."""
    for key, value in old.items():
        if key not in _OURS:
            node[key] = copy.deepcopy(value)
    node["properties"] = {**node["properties"], **{key: value for key, value in old["properties"].items() if key != "previewExposures" or key not in then["properties"]}}
    if old.get("title") not in (None, then.get("title")):
        node["title"] = old["title"]
    for side in ("inputs", "outputs"):
        theirs, ours = ({slot["name"]: slot.get("label") for slot in each[side]} for each in (old, then))
        for slot in node[side]:
            if theirs.get(slot["name"]) and theirs[slot["name"]] != ours.get(slot["name"]):
                slot["label"] = theirs[slot["name"]]


def _keep_settings(node: dict[str, Any], name: str, old: Reading, defs: NodeDefs, moved: dict[tuple[str, str], str]) -> None:
    """Settings that never reach the graph stay too: what happens to a number after each run, or a choice of words like {red|blue}."""
    own, nodedef = old.values(name), defs.get(node["type"])
    fed = {slot["widget"]["name"] for slot in node["inputs"] if "widget" in slot and slot["link"] is not None}
    named = node.get("widgets_values_named")
    for index, widget in enumerate(widget_layout(nodedef, own)):
        if widget.name in own and widget.name not in fed and (name, widget.name) not in moved and index < len(node["widgets_values"]):
            node["widgets_values"][index] = own[widget.name]
            if named is not None:
                named[widget.name] = own[widget.name]
