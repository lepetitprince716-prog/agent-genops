"""Damaged model files stay under a name ComfyUI does not list. One of each is enough beside the models."""
from __future__ import annotations

import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..hub import Call, Handed, Trouble
from ..machine import shown

Move = Callable[[Path, Path], Any]

drawers = Handed("drawers")


def damaged_beside(folder: Path, name: str) -> list[Path]:
    """What was kept of this file, the newest first."""
    ours = re.compile(rf"{re.escape(name)}(-\d+)?\.damaged\d*", re.I)
    try:
        return sorted((path for path in folder.iterdir() if ours.fullmatch(path.name)), key=lambda path: -path.stat().st_ctime)
    except OSError:
        return []


def only_the_newest(call: Call, newest: Path, name: str, move: Move | None = None) -> None:
    """The older ones go where put-away things lie, and can come back from the drawer."""
    for path in damaged_beside(newest.parent, name):
        if path == newest or not drawers:
            continue
        try:
            drawers.put_aside(call, path, move)
        except (OSError, Trouble) as error:
            logging.getLogger("underlight").warning("%s stays where it is: %s", path.name, error)


def said(call: Call, kept: Path, name: str) -> str:
    return call.say("models.kept_damaged", name=name, kept=kept.name, folder=shown(kept.parent))


def told(call: Call, files: list[dict[str, Any]]) -> str:
    found = [(path, file["name"]) for file in files for root in call.places.models.get(file["folder"], ()) for path in damaged_beside(root, file["name"])[:1]]
    return " ".join(said(call, path, name) for path, name in found)
