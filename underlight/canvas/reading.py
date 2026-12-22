from __future__ import annotations

import hashlib
import json
from typing import Any

from .cwc.nodedefs.derive import widget_layout
from .cwc.nodedefs.registry import NodeDefs

IN, OUT = -10, -20


class Reading:
    """What a saved document says, by the names its parts have in the graph it was made from.

    Values are read by name where the editor wrote names, because the order of the settings belongs to the ComfyUI that
    saved the file. `values` holds them as they stand in the document, `graph` as ComfyUI would run them.
    """

    def __init__(self, document: dict[str, Any], defs: NodeDefs) -> None:
        self.document, self.defs = document, defs
        self.inside = {each["id"]: each for each in (document.get("definitions") or {}).get("subgraphs", [])}
        self.hosts = {node["properties"]["underlight"]: node for node in document["nodes"] if "underlight" in node.get("properties", {}) and node["type"] in self.inside}
        self.parts: dict[str, dict[str, Any]] = {}
        self.strangers: list[dict[str, Any]] = []
        self._name: dict[tuple[str | None, int], str] = {}
        for place, nodes in [(None, document["nodes"]), *((card, self.inside[host["type"]]["nodes"]) for card, host in self.hosts.items())]:
            for node in nodes:
                name = node.get("properties", {}).get("underlight")
                if place is None and name in self.hosts and node is self.hosts[name]:
                    continue
                if name is None or name in self.parts:
                    self.strangers.append({"in": place, "node": node})
                    continue
                self.parts[name] = node
                self._name[place, node["id"]] = name
        self.wires = self._wires()

    def _wires(self) -> dict[tuple[str, str], tuple[str, int]]:
        """Where every fed input takes its value from, through the cards."""
        card_of = {host["id"]: card for card, host in self.hosts.items()}
        roots = {link[0]: link for link in self.document["links"]}

        def outside(origin: int, slot: int) -> tuple[str, int] | None:
            if origin in card_of:
                card = card_of[origin]
                back = next((link for link in self._links(card) if link["target_id"] == OUT and link["target_slot"] == slot), None)
                return (self._name[card, back["origin_id"]], back["origin_slot"]) if back and (card, back["origin_id"]) in self._name else None
            return (self._name[None, origin], slot) if (None, origin) in self._name else None

        found: dict[tuple[str, str], tuple[str, int]] = {}
        for (place, id), name in self._name.items():
            links = {link["id"]: link for link in self._links(place)} if place else {}
            for slot in self.parts[name]["inputs"]:
                source = None
                if place is None and slot.get("link") in roots:
                    source = outside(roots[slot["link"]][1], roots[slot["link"]][2])
                elif slot.get("link") in links:
                    link = links[slot["link"]]
                    if link["origin_id"] != IN:
                        source = (self._name[place, link["origin_id"]], link["origin_slot"]) if (place, link["origin_id"]) in self._name else None
                    else:
                        entry = self.hosts[place]["inputs"][link["origin_slot"]]
                        source = outside(roots[entry["link"]][1], roots[entry["link"]][2]) if entry.get("link") in roots else None
                if source:
                    found[name, slot["name"]] = source
        return found

    def _links(self, card: str) -> list[dict[str, Any]]:
        return self.inside[self.hosts[card]["type"]]["links"]

    def values(self, name: str) -> dict[str, Any]:
        """The settings of one part, the ones set on the outside of its card included."""
        node = self.parts[name]
        own = node.get("widgets_values_named")
        if own is None:
            given, nodedef = node.get("widgets_values") or [], self.defs.get(node["type"])
            own = {widget.name: value for widget, value in zip(widget_layout(nodedef, given), given)} if nodedef else {}
        return {**own, **self.set_outside(name)}

    def set_outside(self, name: str) -> dict[str, Any]:
        place = next(place for (place, _), known in self._name.items() if known == name)
        if place is None:
            return {}
        host, node = self.hosts[place], self.parts[name]
        shown = dict(zip([slot["name"] for slot in host["inputs"] if "widget" in slot], host.get("widgets_values") or []))
        shown.update(host.get("widgets_values_named") or {})
        ends = {link["target_slot"]: host["inputs"][link["origin_slot"]]["name"] for link in self._links(place) if link["origin_id"] == IN and link["target_id"] == node["id"]}
        return {slot["widget"]["name"]: shown[ends[index]] for index, slot in enumerate(node["inputs"]) if "widget" in slot and ends.get(index) in shown}

    def wiring(self) -> str:
        """A fingerprint of what is connected to what. It changes when somebody rewires, not when they set or move something."""
        kinds = sorted((name, node["type"]) for name, node in self.parts.items())
        lines = sorted([*end, *source] for end, source in self.wires.items())
        joined = sorted(str(each["node"]["type"]) for each in self.strangers if each["in"] or _joined(each["node"]))
        return hashlib.sha256(json.dumps([kinds, lines, joined]).encode()).hexdigest()[:16]


def _joined(node: dict[str, Any]) -> bool:
    return any(slot.get("link") is not None for slot in node.get("inputs") or []) or any(slot.get("links") for slot in node.get("outputs") or [])
