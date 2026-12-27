from __future__ import annotations

import hashlib
import json
from typing import Any

from .cwc.nodedefs.derive import widget_layout
from .cwc.nodedefs.registry import NodeDefs

IN, OUT = -10, -20
CardPath = tuple[str, ...]
Source = tuple[str, int]


class Reading:
    """What a saved document says, by the names its parts have in the graph it was made from.

    Values are read by name where the editor wrote names, because the order of the settings belongs to the ComfyUI that
    saved the file. A card is known by its path: its own name after those of the cards around it.
    """

    def __init__(self, document: dict[str, Any], defs: NodeDefs) -> None:
        self.document, self.defs = document, defs
        self.inside = {each["id"]: each for each in (document.get("definitions") or {}).get("subgraphs", [])}
        self.hosts: dict[CardPath, dict[str, Any]] = {}
        self.parts: dict[str, dict[str, Any]] = {}
        self.home: dict[str, CardPath] = {}
        self.strangers: list[dict[str, Any]] = []
        self._nodes: dict[CardPath, dict[int, dict[str, Any]]] = {}
        self._links: dict[CardPath, dict[int, dict[str, Any]]] = {}
        self._name: dict[tuple[CardPath, int], str] = {}
        self._enter((), document["nodes"], [dict(zip(("id", "origin_id", "origin_slot", "target_id", "target_slot", "type"), link)) for link in document["links"]], frozenset())
        self.wires = {(name, slot["name"]): source for name, node in self.parts.items() for slot in node["inputs"] if isinstance(source := self._comes_from(self.home[name], slot), tuple)}

    def _enter(self, level: CardPath, nodes: list[dict[str, Any]], links: list[dict[str, Any]], around: frozenset[str]) -> None:
        self._nodes[level], self._links[level] = {node["id"]: node for node in nodes}, {link["id"]: link for link in links}
        for node in nodes:
            name = node.get("properties", {}).get("underlight")
            path = (*level, name)
            if name is not None and node["type"] in self.inside and node["type"] not in around and path not in self.hosts:
                self.hosts[path] = node
                inner = self.inside[node["type"]]
                self._enter(path, inner["nodes"], inner["links"], around | {node["type"]})
            elif name is None or name in self.parts or node["type"] in self.inside:
                self.strangers.append({"in": level, "node": node})
            else:
                self.parts[name], self.home[name], self._name[level, node["id"]] = node, level, name

    def _comes_from(self, level: CardPath, slot: dict[str, Any]) -> Source | dict[str, Any] | None:
        """The part a wire starts at, through all levels, or the setting on a card it ends at: `{"value": ...}`."""
        link = self._links[level].get(slot.get("link"))
        if link is None:
            return None
        if link["origin_id"] == IN:
            host = self.hosts[level]
            entry = host["inputs"][link["origin_slot"]]
            if entry.get("link") is not None:
                return self._comes_from(level[:-1], entry)
            return {"value": shown[entry["name"]]} if entry["name"] in (shown := _shown(host)) else None
        origin, origin_slot = link["origin_id"], link["origin_slot"]
        while (level, origin) not in self._name:
            node = self._nodes[level].get(origin, {})
            level = (*level, node.get("properties", {}).get("underlight", ""))
            back = next((each for each in self._links.get(level, {}).values() if each["target_id"] == OUT and each["target_slot"] == origin_slot), None)
            if back is None or self.hosts[level] is not node:
                return None
            origin, origin_slot = back["origin_id"], back["origin_slot"]
        return self._name[level, origin], origin_slot

    def values(self, name: str) -> dict[str, Any]:
        """The settings of one part, the ones set on the outside of its cards included."""
        node = self.parts[name]
        own = node.get("widgets_values_named")
        if own is None:
            given, nodedef = node.get("widgets_values") or [], self.defs.get(node["type"])
            own = {widget.name: value for widget, value in zip(widget_layout(nodedef, given), given)} if nodedef else {}
        return {**own, **self.set_outside(name)}

    def set_outside(self, name: str) -> dict[str, Any]:
        found = {slot["widget"]["name"]: self._comes_from(self.home[name], slot) for slot in self.parts[name]["inputs"] if "widget" in slot}
        return {setting: source["value"] for setting, source in found.items() if isinstance(source, dict)}

    def wiring(self) -> str:
        """A fingerprint of what is connected to what. It changes when somebody rewires, not when they set or move something."""
        kinds = sorted((name, node["type"]) for name, node in self.parts.items())
        lines = sorted([*end, *source] for end, source in self.wires.items())
        joined = sorted(str(each["node"]["type"]) for each in self.strangers if each["in"] or _joined(each["node"]))
        return hashlib.sha256(json.dumps([kinds, lines, joined]).encode()).hexdigest()[:16]


def _shown(host: dict[str, Any]) -> dict[str, Any]:
    by_place = zip([slot["name"] for slot in host["inputs"] if "widget" in slot], host.get("widgets_values") or [])
    return {**dict(by_place), **(host.get("widgets_values_named") or {})}


def _joined(node: dict[str, Any]) -> bool:
    return any(slot.get("link") is not None for slot in node.get("inputs") or []) or any(slot.get("links") for slot in node.get("outputs") or [])
