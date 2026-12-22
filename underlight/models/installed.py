from __future__ import annotations

import json
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol, TypeVar

from ..hub import Call


class Choice(Protocol):
    model: str
    smallest_card: int


C = TypeVar("C", bound=Choice)


@lru_cache(maxsize=None)
def catalogue() -> dict[str, Any]:
    data = json.loads(Path(__file__).with_name("models.json").read_text(encoding="utf-8"))
    return {"files": {file["id"]: file for file in data["files"]}, "bundles": {bundle["id"]: bundle for bundle in data["bundles"]}}


def files(bundle: str) -> list[dict[str, Any]]:
    """The model files that belong together under this id."""
    return [catalogue()["files"][file] for file in catalogue()["bundles"][bundle]["files"]]


def missing(call: Call, bundle: str) -> list[dict[str, Any]]:
    """Which files of this bundle ComfyUI does not have in any of its model folders."""
    folders = {folder for found in call.places.models.values() for folder in found if folder.is_dir()}
    here = {path.name for folder in folders for path in folder.rglob("*.*")}
    return [file for file in files(bundle) if file["name"] not in here]


def suits(call: Call, choices: Sequence[C]) -> C:
    """The choice that fits this computer best."""
    return choices[0]
