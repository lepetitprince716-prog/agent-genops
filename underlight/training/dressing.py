from __future__ import annotations

from typing import Any


def put_on(graph: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    """The graph with a style between the part called `model` and everything that used it."""
    dressed = {name: {**part, "inputs": {port: ["style", 0] if value == ["model", 0] else value for port, value in part["inputs"].items()}} for name, part in graph.items()}
    return {**dressed, "style": {**node, "inputs": {**node["inputs"], "model": ["model", 0]}}}
