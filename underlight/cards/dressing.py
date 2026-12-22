from __future__ import annotations

import copy
import os
from typing import Any

_PART = "style"


def put_on(graph: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    """The graph with a style on its model: `node` takes the part called `model`, and everything that used that model takes the node instead."""
    dressed = copy.deepcopy(graph)
    for name, other in dressed.items():
        if name != "_sheet":
            other["inputs"] = {port: [_PART, 0] if value == ["model", 0] else value for port, value in other["inputs"].items()}
    dressed[_PART] = {**node, "inputs": {**node["inputs"], "model": ["model", 0]}}
    sheet = dressed.get("_sheet", {})
    for card in sheet.get("cards", {}).values():
        if "model" in card["parts"]:
            card["parts"].insert(card["parts"].index("model") + 1, _PART)
    return dressed


def from_drawer(file: str, strength: float) -> dict[str, Any]:
    return {"class_type": "LoraLoaderModelOnly", "inputs": {"lora_name": file.replace("/", os.sep), "strength_model": strength}}
