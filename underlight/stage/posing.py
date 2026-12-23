"""Asks ComfyUI for the pose in a picture and waits for it. The same picture is read once."""
from __future__ import annotations

import hashlib
import json
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from ..hub import Call, Repair, Trouble, jobs, sheets
from ..hub.pictures import path_of
from ..models import as_comfy_names, missing, told_size
from . import photo

RULE = 1
_GRAPH = Path(__file__).parent / "graphs" / "pose.json"
_asked: dict[str, str] = {}


def taken(call: Call, picture: str) -> dict[str, Any] | None:
    """The pose as `photo.Pose` tells it, or None when it is still being read."""
    path = _path(call, picture)
    key = hashlib.sha256(path.read_bytes() + str(RULE).encode()).hexdigest()[:24]
    kept, until = photo.file_of(call.places.data, key), time.monotonic() + min(call.patience, 25)
    while not kept.is_file():
        prompt = _asked.get(key) or _asked.setdefault(key, _ask(call, path, key))
        entry = call.running().get(f"/history/{prompt}").get(prompt)
        if entry is not None and not kept.is_file():
            _asked.pop(key, None)
            raise _failed(call, entry)
        if time.monotonic() > until:
            return None
        time.sleep(0.2)
    _asked.pop(key, None)
    found = json.loads(kept.read_text(encoding="utf-8"))
    if not found:
        raise Trouble("nobody_in_picture")
    return found


def _path(call: Call, picture: str) -> Path:
    """The page only names what lies in the input folder. The person's own AI can read the disk anyway."""
    sheet, _, version = picture.strip().partition("/")
    if sheet.isalnum() and (call.places.data / "sheets" / f"{sheet}.json").is_file():
        return path_of(call, sheets.read(call, sheet).id, version)
    folder = call.places.input.resolve()
    path = (folder / picture.strip().strip('"')).resolve()
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("no_such_picture", Repair("take_pose"), given=picture)
    return path


def _ask(call: Call, path: Path, key: str) -> str:
    if absent := missing(call, "pose"):
        raise Trouble("model_missing", Repair("get_ready", {"model": "pose"}), model="SDPose", files=", ".join(file["name"] for file in absent), size=told_size(sum(file["bytes"] for file in absent)))
    folder = call.places.input / "underlight"
    folder.mkdir(parents=True, exist_ok=True)
    if not path.is_relative_to(call.places.input.resolve()):
        path = Path(shutil.copyfile(path, folder / f"pose-{key}{path.suffix.lower()}"))
    graph = json.loads(_GRAPH.read_text(encoding="utf-8"))
    graph["picture"]["inputs"]["image"] = path.resolve().relative_to(call.places.input.resolve()).as_posix()
    graph["pose"]["inputs"]["name"] = key
    if missing(call, "depth"):  # poorer without, and still a pose
        del graph["depth"], graph["depth_model"], graph["pose"]["inputs"]["depth"]
    else:
        graph = as_comfy_names(call, "depth", graph)
    prompt = str(uuid.uuid4())
    call.running().post("/prompt", {"prompt": as_comfy_names(call, "pose", graph), "prompt_id": prompt, "client_id": jobs.CLIENT}, timeout=40)
    return prompt


def _failed(call: Call, entry: dict[str, Any]) -> Trouble:
    said = dict((entry.get("status") or {}).get("messages") or [])
    if error := said.get("execution_error"):
        return jobs.explained(call, jobs.Failure(error.get("exception_type", ""), str(error.get("exception_message", "")).strip(), error.get("node_type", ""), "".join(error.get("traceback") or [])))
    return Trouble("nobody_in_picture")
