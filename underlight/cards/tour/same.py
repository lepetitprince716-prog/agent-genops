"""Whether two doors send ComfyUI the same job. The seed is drawn by lot, and the sheet's own name stands in the names of its files."""
from __future__ import annotations

import json
from typing import Any

from ...canvas.compare import differences
from .desk import Desk

_LOTS = {"seed", "noise_seed"}


def kept(desk: Desk, sheet: str, version: str) -> dict[str, Any]:
    """The graph of a version as the desk wrote it down. Its nodes have the numbers they have in the editor."""
    return {"graph": json.loads((desk.places.data / "graphs" / sheet / f"{version}.json").read_text("utf-8"))["graph"], "sheet": sheet}


def told(desk: Desk, one: dict[str, Any], other: dict[str, Any], lead: str = "") -> dict[str, Any]:
    """`lead` stands before what a person writes for this model, and an AI is asked to write it itself."""
    named = json.loads(json.dumps(other["graph"], ensure_ascii=False).replace(other.get("sheet") or one["sheet"], one["sheet"]))
    differs = differences(_plain(one["graph"], lead), _plain(named, lead), {}, desk.definitions())
    return {"same": not differs, "differs": [line[:400] for line in differs]}


def _plain(graph: dict[str, Any], lead: str) -> dict[str, Any]:
    def said(name: str, value: Any) -> Any:
        if name in _LOTS and isinstance(value, int):
            return 0
        return value.removeprefix(lead) if isinstance(value, str) else value

    return {id: {**node, "inputs": {name: said(name, value) for name, value in node["inputs"].items()}} for id, node in graph.items()}
