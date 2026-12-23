from __future__ import annotations

from typing import Any

from .recipe import is_link

UNKNOWN = object()


class Arriving:
    """The number a wire will bring when the graph runs, as far as it can be read off without running it: constants and
    switches are followed, everything else is UNKNOWN."""

    def __init__(self, nodes: dict[str, Any]) -> None:
        self.nodes = nodes

    def at(self, name: str, slot: int) -> Any:
        return self._follow([name, slot], frozenset())

    def _follow(self, given: Any, seen: frozenset[str]) -> Any:
        if not is_link(given):
            return given
        name, node = given[0], self.nodes[given[0]]
        if name in seen:
            return UNKNOWN
        kind, inputs, seen = node["class_type"], node["inputs"], seen | {name}
        if kind.startswith("Primitive") and "value" in inputs:
            return self._follow(inputs["value"], seen)
        if kind == "ComfySwitchNode":
            switch = self._follow(inputs.get("switch"), seen)
            return self._follow(inputs.get("on_true" if switch else "on_false", UNKNOWN), seen) if isinstance(switch, bool) else UNKNOWN
        return UNKNOWN
