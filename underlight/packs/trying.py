"""Runs small graphs in a fitting room and compares what the old set and the new one made of them."""
from __future__ import annotations

import copy
import time
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from ..hub.comfy import Refused
from .room import Room

SMALL = 512
FEW = 4
# Two runs on a graphics card differ by a little even when nothing changed. Mean difference per colour value, out of 255.
ALIKE = 2.0


@dataclass(frozen=True)
class Tried:
    """`said` is why it failed, empty when it ran. `picture` is the first one it made."""

    said: str = ""
    picture: bytes = b""
    seconds: float = 0


def small(graph: dict[str, Any]) -> dict[str, Any]:
    """The same graph with a small paper, and few steps where nothing else depends on their number: enough to see whether it still runs."""
    graph = copy.deepcopy(graph)
    for node in graph.values():
        given = node["inputs"]
        if "width" in given and "height" in given and ("Latent" in node["class_type"] or "EmptyImage" == node["class_type"]):
            given.update(width=SMALL, height=SMALL)
        if node["class_type"] == "KSampler" and isinstance(given.get("steps"), int):
            given["steps"] = min(given["steps"], FEW)
    return graph


def run(room: Room, graph: dict[str, Any], longest: float, waiting: Callable[[], None] = lambda: None) -> Tried:
    began = time.monotonic()
    try:
        job = room.comfy.post("/prompt", {"prompt": graph, "client_id": "underlight-trial"})["prompt_id"]
    except Refused as refused:
        return Tried(_refusal(refused.body))
    while True:
        waiting()
        if not room.lives:
            return Tried("ComfyUI closed")
        if time.monotonic() - began > longest:
            return Tried(f"not done after {longest:.0f} s")
        if entry := room.comfy.get(f"/history/{job}").get(job):
            break
        time.sleep(0.2)
    seconds = round(time.monotonic() - began, 1)
    error = next((data for kind, data in entry["status"]["messages"] if kind == "execution_error"), None)
    if error:
        return Tried(f"{error['node_type']}: {str(error['exception_message']).strip().splitlines()[0][:160]}")
    made = [item for output in entry["outputs"].values() for item in output.get("images", [])]
    if not made:
        return Tried("nothing was made")
    first = made[0]
    return Tried(picture=room.comfy.bytes(f"/view?filename={first['filename']}&subfolder={first['subfolder']}&type={first['type']}"), seconds=seconds)


def alike(one: bytes, other: bytes) -> bool:
    import numpy
    from PIL import Image

    first, second = (numpy.asarray(Image.open(BytesIO(raw)).convert("RGB"), dtype="float32") for raw in (one, other))
    return first.shape == second.shape and float(abs(first - second).mean()) < ALIKE


def _refusal(body: Any) -> str:
    if isinstance(body, dict):
        for node in (body.get("node_errors") or {}).values():
            for error in node.get("errors", []):
                return f"{node.get('class_type')}: {error.get('message')} {error.get('details', '')}".strip()[:160]
        if isinstance(body.get("error"), dict):
            return str(body["error"].get("message"))[:160]
    return str(body)[:160]
