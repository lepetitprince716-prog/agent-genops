from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from .cwc.nodedefs.registry import NodeDefs


def of(definitions: dict[str, Any], nodes: dict[str, Any]) -> NodeDefs:
    """What ComfyUI says about the nodes of one graph. Reading all of them takes a third of a second, so only these are read."""
    used = {node["class_type"] for node in nodes.values()}
    return _read(json.dumps({name: definitions[name] for name in sorted(used) if name in definitions}))


@lru_cache(maxsize=32)
def _read(entries: str) -> NodeDefs:
    return NodeDefs.load(object_info=json.loads(entries))
