"""A file of a network that cannot be read: who opened it says so, and the desk offers to fetch it again."""
from __future__ import annotations

import os
from pathlib import Path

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
    file = next(id for id, file in catalogue()["files"].items() if file["name"] == path.name)
    holding = [id for id, bundle in catalogue()["bundles"].items() if file in bundle["files"]]
    left = to_fetch(call, holding, index(call, {catalogue()["files"][one]["folder"] for id in holding for one in catalogue()["bundles"][id]["files"]}))
    model = min(holding, key=lambda id: sum(one["bytes"] for one in missing(call, id)))
    return Trouble("network_damaged", Repair("get_ready", {"model": model}), name=path.name, size=told_download(call, left[model]))


@jobs.explains
def _explain(call: Call, failure: jobs.Failure) -> Trouble | None:
    if not failure.kind.endswith("Damaged"):
        return None
    path = Path(failure.message.rpartition("Fetch it again: ")[2].strip())
    return trouble(call, path) if path.name in {file["name"] for file in catalogue()["files"].values()} else None
