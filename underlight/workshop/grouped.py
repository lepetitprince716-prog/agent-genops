"""Group nodes, the folded nodes ComfyUI had before there were sheets inside sheets. Old files still hold them; the editor unfolds them when it opens one."""
from __future__ import annotations

import copy
from typing import Any

from ..canvas import NodeDefs, slot_layout, widget_layout

_BEGINS = ("workflow>", "workflow/")


def kinds(document: dict[str, Any]) -> set[str]:
    """The nodes inside them, whose definitions are needed to unfold them."""
    return {_part(each)["type"] for one in _known(document).values() for each in one.get("nodes") or []}


def inside(document: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """The nodes each kind of group node stands for, by the kind a node of it has."""
    return {f"{begin}{name}": [_part(each) for each in one.get("nodes") or []] for name, one in _known(document).items() for begin in _BEGINS}


def unfolded(document: dict[str, Any], defs: NodeDefs) -> dict[str, Any]:
    """The document with their parts in their place. One that does not fit its own description stays, and is then a node nobody knows."""
    known = _known(document)
    folded = [node for node in document["nodes"] if _name(node["type"]) in known]
    if not folded:
        return document
    document = copy.deepcopy(document)
    for host in [node for node in document["nodes"] if _name(node["type"]) in known]:
        _unfold(document, host, known[_name(host["type"])], defs)
    return document


def _known(document: dict[str, Any]) -> dict[str, Any]:
    return (document.get("extra") or {}).get("groupNodes") or {}


def _name(kind: str) -> str:
    return next((kind[len(begin) :] for begin in _BEGINS if kind.startswith(begin)), "")


def _part(given: Any) -> dict[str, Any]:
    """Written as an object, or in short as its type, its place and its values."""
    return {**given} if isinstance(given, dict) else {"type": given[0], "index": given[1], "widgets_values": given[2] if len(given) > 2 else None}


def _unfold(document: dict[str, Any], host: dict[str, Any], group: dict[str, Any], defs: NodeDefs) -> None:
    parts = [_part(each) for each in group["nodes"]]
    wires = [link for link in group.get("links") or [] if link[0] is not None]
    fed = {(link[2], link[3]) for link in wires}
    leaving = {(link[0], link[1]) for link in wires}
    outside = {(place, slot) for place, slot, *_ in group.get("external") or [] if isinstance(place, int)}
    values = [*(host.get("widgets_values") or [])]
    number = max([node["id"] for node in document["nodes"] if isinstance(node["id"], int)] + [0])
    link_number = max([link[0] for link in document["links"]] + [0])
    made, ins, outs = [], [], []
    for place, part in enumerate(parts):
        nodedef = defs.get(part["type"])
        if nodedef is None:
            return
        slots = [slot for slot in slot_layout(nodedef, part.get("widgets_values")) if not slot.widget]
        shown = [widget for widget in widget_layout(nodedef, part.get("widgets_values"))]
        taken, values = values[: len(shown)], values[len(shown) :]
        made.append({
            "id": f"{host['id']}:{number + 1 + place}", "type": part["type"], "pos": host["pos"], "size": [210, 100], "mode": host.get("mode", 0), "widgets_values": taken if len(taken) == len(shown) else part.get("widgets_values") or [],
            "inputs": [{"name": slot.name, "type": slot.type, "link": None} for slot in slots], "outputs": [{"name": out.name, "type": out.type, "links": []} for out in nodedef.outputs], "properties": {},
            **({"title": part["title"]} if part.get("title") else {}),
        })
        ins += [(place, slot) for slot in range(len(slots)) if (place, slot) not in fed]
        outs += [(place, slot) for slot in range(len(nodedef.outputs)) if (place, slot) not in leaving or (place, slot) in outside]
    if len(ins) < len(host.get("inputs") or []) or len(outs) < len(host.get("outputs") or []):
        return

    def join(origin: Any, origin_slot: int, target: dict[str, Any], slot: int, kind: Any) -> None:
        nonlocal link_number
        link_number += 1
        document["links"].append([link_number, origin, origin_slot, target["id"], slot, kind])
        target["inputs"][slot]["link"] = link_number

    for origin, origin_slot, target, slot, *_ in wires:
        join(made[origin]["id"], origin_slot, made[target], slot, made[origin]["outputs"][origin_slot]["type"])
    for link in [link for link in document["links"] if link[3] == host["id"]]:
        place, slot = ins[link[4]]
        link[3], link[4] = made[place]["id"], slot
        made[place]["inputs"][slot]["link"] = link[0]
    for link in [link for link in document["links"] if link[1] == host["id"]]:
        place, slot = outs[link[2]]
        link[1], link[2] = made[place]["id"], slot
    document["nodes"] = [node for node in document["nodes"] if node is not host] + made
