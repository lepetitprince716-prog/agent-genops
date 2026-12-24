"""Whether two doors send ComfyUI the same job. The seed is drawn by lot, and the sheet's own name stands in the names of its files."""
from __future__ import annotations

import json
from typing import Any

from ...canvas import compare
from .desk import Desk

_LOTS = {"seed", "noise_seed"}
_A_SENTENCE = 24


def kept(desk: Desk, sheet: str, version: str) -> dict[str, Any]:
    """The graph of a version as the desk wrote it down. Its nodes have the numbers they have in the editor."""
    return {"graph": json.loads((desk.places.data / "graphs" / sheet / f"{version}.json").read_text("utf-8"))["graph"], "sheet": sheet}


def told(desk: Desk, one: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
    named = json.loads(json.dumps(other["graph"], ensure_ascii=False).replace(other.get("sheet") or one["sheet"], one["sheet"]))
    differs = compare.differences(_without_lots(one["graph"]), _dressed_alike(one["graph"], _without_lots(named)), {}, desk.definitions())
    return {"same": not differs, "differs": [line[:400] for line in differs]}


def _without_lots(graph: dict[str, Any]) -> dict[str, Any]:
    return {id: {**node, "inputs": {name: 0 if name in _LOTS and isinstance(value, int) else value for name, value in node["inputs"].items()}} for id, node in graph.items()}


def framed(its: str, value: str) -> bool:
    """Whether each line of these words stands in the same line there, with or without its full stop."""
    mine, there = its.split("\n"), value.split("\n")
    return len(mine) == len(there) and all(one.rstrip(".") in other for one, other in zip(mine, there))


def _dressed_alike(one: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
    """Before what a person writes the desk puts words of its own, the kind of drawing for example. An AI is asked to write them itself."""

    def said(id: str, name: str, value: Any) -> Any:
        its = one.get(id, {"inputs": {}})["inputs"].get(name)
        return its if isinstance(its, str) and isinstance(value, str) and len(its) > _A_SENTENCE and framed(its, value) else value

    return {id: {**node, "inputs": {name: said(id, name, value) for name, value in node["inputs"].items()}} for id, node in other.items()}
