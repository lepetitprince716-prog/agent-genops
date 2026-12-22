from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from ..hub import Repair, Trouble
from .cwc.nodedefs.registry import NodeDefs


def of(definitions: dict[str, Any], nodes: dict[str, Any]) -> NodeDefs:
    """What ComfyUI says about the nodes of one graph. Reading all of them takes a third of a second, so only these are read."""
    used = {node["class_type"] for node in nodes.values()}
    if unknown := sorted(used - definitions.keys()):
        raise Trouble("nodes_unknown", Repair("check_computer"), nodes=", ".join(unknown))
    return of_types(definitions, used)


def of_types(definitions: dict[str, Any], used: set[str]) -> NodeDefs:
    return _read(json.dumps({name: definitions[name] for name in sorted(used) if name in definitions}))


@lru_cache(maxsize=32)
def _read(entries: str) -> NodeDefs:
    return NodeDefs.load(object_info=(known := json.loads(entries)), only=known)
