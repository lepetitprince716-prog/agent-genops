"""What a new version of a node takes away from somebody who used the old one."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from .uses import Use, UsedNode

Kind = Literal["node_gone", "input_gone", "input_new", "option_gone", "output_changed", "values_shifted"]
_IN_A_FIELD = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"}


@dataclass(frozen=True)
class Broken:
    kind: Kind
    node: str
    what: str = ""


def broken(use: Use, old: dict[str, Any], new: dict[str, Any]) -> list[Broken]:
    """Only what worked before counts. A node the old set did not know was missing already."""
    found = {}
    for node in use.nodes:
        if node.type in old and (one := _node(node, old[node.type], new.get(node.type))):
            found[one] = None
    return list(found)


def lacks_a_node(use: Use, nodes: dict[str, Any]) -> bool:
    return use.kind == "card" and any(node.type not in nodes for node in use.nodes)


def _node(used: UsedNode, old: dict[str, Any], new: dict[str, Any] | None) -> Broken | None:
    name = old.get("display_name") or used.type
    if new is None:
        return Broken("node_gone", name)
    had, has = _inputs(old), _inputs(new)
    for port in (*used.linked, *used.given):
        if port in had and port not in has:
            return Broken("input_gone", name, port)
    for port, (kind, options, required) in has.items():
        if required and port not in had and port not in used.linked and port not in used.given and (used.by_place is False or kind not in _IN_A_FIELD):
            return Broken("input_new", name, port)
    for port, value in used.given.items():
        before, after = had.get(port, ("", (), False))[1], has.get(port, ("", (), False))[1]
        if after and value in before and value not in after:
            return Broken("option_gone", name, f"{port}: {value}")
    for place, kind in used.taken.items():
        before = old["output"][place] if place < len(old["output"]) else kind
        after = new["output"][place] if place < len(new["output"]) else None
        if after is None or not _goes_with(before, after):
            return Broken("output_changed", name, str((old.get("output_name") or old["output"])[place]) if place < len(old["output"]) else str(place + 1))
    if used.by_place and _shifted(_row(old), _row(new)):
        return Broken("values_shifted", name)
    return None


def _inputs(definition: dict[str, Any]) -> dict[str, tuple[str, tuple[Any, ...], bool]]:
    """Every input with its type, the options it offers, and whether it must be given."""
    found = {}
    for part in ("required", "optional"):
        for name, spec in (definition["input"].get(part) or {}).items():
            kind = spec[0]
            more = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
            options = tuple(kind) if isinstance(kind, list) else tuple(more.get("options") or ()) if kind == "COMBO" else ()
            found[name] = ("COMBO" if isinstance(kind, list) else str(kind), tuple(o for o in options if isinstance(o, (str, int, float))), part == "required")
    return found


def _shifted(had: list[tuple[str, str]], has: list[tuple[str, str]]) -> bool:
    """The editor fills the fields by place. A field with a new name in the old place still gets its value."""
    old, new = ({name for name, _ in row} for row in (had, has))
    return len(has) < len(had) or any(a != b and (a[0] in new or b[0] in old or a[1] != b[1]) for a, b in zip(had, has))


def _row(definition: dict[str, Any]) -> list[tuple[str, str]]:
    order = definition.get("input_order") or {}
    inputs = _inputs(definition)
    names = [name for part in ("required", "optional") for name in order.get(part, [])] or list(inputs)
    return [(name, inputs[name][0]) for name in names if name in inputs and inputs[name][0] in _IN_A_FIELD]


def _goes_with(before: Any, after: Any) -> bool:
    kinds = [set(str("COMBO" if isinstance(kind, list) else kind).split(",")) for kind in (before, after)]
    return "*" in kinds[0] | kinds[1] or bool(kinds[0] & kinds[1])
