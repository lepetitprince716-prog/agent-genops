from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..hub import Trouble, near

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Offer:
    """One pack in the one version we read and tried. `contents` is the hash of its files, `registry` its id at registry.comfy.org or empty.

    `python` holds, per Python version, the packages it adds and what it expects of those ComfyUI brings. `proof` is a small graph
    that shows it works, `weights` the model files it uses, `nodes` everything it must bring. `loads_last`: it takes over names that other packs use.
    """

    id: str
    name: str
    folder: str
    version: str
    registry: str
    url: str
    home: str
    bytes: int
    contents: str
    license: str
    needs: list[str]
    python: dict[str, dict[str, Any]]
    nodes: list[str]
    smallest_card: int
    tried_with: list[str]
    cards: list[str] = field(default_factory=list)
    weights: list[dict[str, Any]] = field(default_factory=list)
    proof: str = ""
    loads_last: bool = False

    @property
    def path(self) -> str:
        """Below the packs' home. The `@` keeps it apart from a copy the person has, and ComfyUI's page shows the name before it."""
        return f"nodes/{self.id}/{self.version}/{self.folder}@{self.version}"


@dataclass(frozen=True)
class Wheel:
    file: str
    name: str
    url: str
    sha256: str
    bytes: int
    license: str
    module: str = ""

    @property
    def version(self) -> str:
        return self.file.split("-")[1]

    @property
    def folder(self) -> str:
        return f"{self.name}-{self.version}-{self.sha256[:8]}"


def offers() -> dict[str, Offer]:
    return {**_ours(), **_practice()}


@lru_cache(maxsize=None)
def _ours() -> dict[str, Offer]:
    return _read(HERE / "offers.json")


def _practice() -> dict[str, Offer]:
    """The stories bring packs of their own. They change between two clicks, so the file is read each time."""
    practice = os.environ.get("UNDERLIGHT_PRACTICE_PACKS")
    return _read(Path(practice)) if practice and os.environ.get("UNDERLIGHT_DEV") else {}


def _read(path: Path) -> dict[str, Offer]:
    return {offer["id"]: Offer(**offer) for offer in json.loads(path.read_text(encoding="utf-8"))}


@lru_cache(maxsize=None)
def wheels() -> dict[str, Wheel]:
    return {file: Wheel(file, **wheel) for file, wheel in json.loads((HERE / "wheels.json").read_text(encoding="utf-8")).items()}


def offer(id: str) -> Offer:
    if id not in offers():
        raise Trouble("unknown_pack", given=id, nearest=", ".join(near(id, offers())))
    return offers()[id]


def this_python() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}"
