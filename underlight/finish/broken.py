"""A file of a network that cannot be read: who opened it says so, and the desk offers to fetch it again."""
from __future__ import annotations

import os
from pathlib import Path

from ..cards import shelf
from ..hub import Call, Repair, Trouble, jobs
from ..models import catalogue, index, missing, only_the_newest, to_fetch, told_download


class Damaged(ValueError):
    def __init__(self, path: Path) -> None:
        super().__init__(f"{path.name} is damaged and cannot be read. Fetch it again: {path}")
        self.path = path


def trouble(call: Call, path: Path) -> Trouble:
    """A file of the right size counts as here, so a damaged one is put beside itself under another name first. It is kept."""
    aside = next(free for n in range(1000) if not (free := path.with_name(f"{path.name}.damaged{n or ''}")).exists())
    try:
        os.replace(path, aside)
        only_the_newest(call, aside, path.name)
    except OSError:  # somebody holds it open, or put it aside a moment ago
        pass
    return told(call, path.name)


def put_aside(call: Call, name: str) -> bool:
    """Whether this file was found damaged before and has not come again since."""
    return any(True for folder in call.places.models.get("detection", ()) for _ in Path(folder).glob(f"{name}.damaged*"))


def told(call: Call, name: str) -> Trouble:
    file = next(file for file in catalogue()["files"].values() if file["name"] == name)
    holding = [id for id, bundle in catalogue()["bundles"].items() if any(catalogue()["files"][one] is file for one in bundle["files"])]
    ours = [choice.model for choice in shelf.card("face_and_hands").choices if choice.model in holding] or holding
    model = min(ours, key=lambda id: sum(one["bytes"] for one in missing(call, id)))
    left = to_fetch(call, [model], index(call, {catalogue()["files"][one]["folder"] for one in catalogue()["bundles"][model]["files"]}))
    return Trouble("network_damaged", Repair("get_ready", {"model": model}), name=name, size=told_download(call, max(left[model], file["bytes"])))


@jobs.explains
def _explain(call: Call, failure: jobs.Failure) -> Trouble | None:
    if not failure.kind.endswith("Damaged"):
        return None
    path = Path(failure.message.rpartition("Fetch it again: ")[2].strip())
    return trouble(call, path) if path.name in {file["name"] for file in catalogue()["files"].values()} else None
