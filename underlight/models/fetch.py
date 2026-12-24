from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from ..hub import nearest
from .model_list import link


def fetch(file: dict[str, Any], target: Path, report: nearest.Report, note: nearest.Note = lambda key, host: None) -> None:
    """Bring a listed file from the nearest of its sources and of the places that keep copies of them."""
    places = [link(source) for source in file["sources"]]
    if "login" not in file:
        places = list(dict.fromkeys([*places, *(other for place in places for other in nearest.also(place))]))
    nearest.fetch(places, target, file["bytes"], file["sha256"], report, note)


def itself(lying: Path) -> Path:
    """The file behind a link. A hard link to a link is one more link, and leads nowhere from another folder."""
    return lying.resolve() if lying.is_symlink() else lying


def take_over(file: dict[str, Any], lying: Path, target: Path, report: nearest.Report) -> bool:
    """Use a file that another ComfyUI on this computer has: linked on the same drive, copied from another. False when it is not the same file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if nearest.hash_of(lying, lambda done: report(done, "check")) != file["sha256"]:
        return False
    if not target.exists():
        try:
            os.link(itself(lying), target)
            return True
        except OSError:
            pass
    with nearest.held(nearest.part_of(target), lambda: report(0, "copy")) as part, lying.open("rb") as source:
        part.truncate(0)
        part.seek(0)
        whole = hashlib.sha256()
        while block := source.read(8 * nearest.BLOCK):
            part.write(block)
            whole.update(block)
            report(part.tell(), "copy")
        if whole.hexdigest() != file["sha256"]:
            part.truncate(0)
            return False
    nearest.settle(nearest.part_of(target), target)
    return True
