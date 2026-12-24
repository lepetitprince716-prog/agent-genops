"""The packs a person installed themselves: which they are, in which version, and what is known about it. Only read, never touched."""
from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..hub import Call, places
from . import at_start
from .offers import HERE, Offer, offers
from .packages import fits


@dataclass(frozen=True)
class Theirs:
    """`id` is what the pack calls itself, written plainly; `version` is empty when it does not say."""

    folder: Path
    id: str
    version: str
    commit: str = ""


@dataclass(frozen=True)
class Hole:
    """`lets` says what a stranger could do with it. `mended` is the first good version, empty while there is none."""

    names: tuple[str, ...]
    name: str
    versions: str
    mended: str
    lets: str
    source: str


def installed(call: Call) -> list[Theirs]:
    home = at_start.home(call.places.user)
    return [known(path) for folder in _folders(call) if not folder.is_relative_to(home) and folder.is_dir() for path in sorted(folder.iterdir()) if _is_pack(path)]


def offer_for(pack: Theirs) -> Offer | None:
    return next((offer for offer in offers().values() if pack.id in _names(offer)), None)


def copies_of(call: Call, offer: Offer) -> list[Theirs]:
    return [pack for pack in installed(call) if pack.id in _names(offer)]


def as_new_as(pack: Theirs, version: str) -> bool:
    """Whether a copy is that version or a later one. Where one of the two is no number, only the same counts."""
    return version in (pack.version, pack.commit) or (_readable(pack.version) and _readable(version) and fits(pack.version, f">={version}"))


@lru_cache(maxsize=None)
def holes() -> tuple[Hole, ...]:
    return tuple(Hole(**{**hole, "names": tuple(hole["names"])}) for hole in json.loads((HERE / "holes.json").read_text(encoding="utf-8")))


def hole_in(id: str, version: str) -> Hole | None:
    """A version that does not say its number is not accused, unless every version is bad."""
    return next((hole for hole in holes() if id in hole.names and (not hole.versions or (version and _readable(version) and fits(version, hole.versions)))), None)


def plain(name: str) -> str:
    return re.sub(r"[-_. ]+", "-", name).lower()


def _names(offer: Offer) -> set[str]:
    return {plain(name) for name in (offer.folder, offer.registry, offer.home.rsplit("/", 1)[-1]) if name}


def _folders(call: Call) -> Iterable[Path]:
    folder_paths = sys.modules.get("folder_paths")
    return [Path(folder) for folder in folder_paths.get_folder_paths("custom_nodes")] if folder_paths else [places.PACK.parent]


def _is_pack(path: Path) -> bool:
    if path.name.startswith((".", "__")) or path.name.endswith(".disabled"):
        return False
    return path.is_dir() and (path / "__init__.py").is_file() and path.resolve() != places.PACK.resolve()


def known(folder: Path) -> Theirs:
    text = _read(folder / "pyproject.toml").split("[tool", 1)[0]
    name, version = re.search(r'^name\s*=\s*"([^"]+)"', text, re.M), re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    return Theirs(folder, plain(name[1] if name else re.sub(r"(-(main|master))?(@.*)?$", "", folder.name)), version[1] if version else "", _commit(folder))


def _commit(folder: Path) -> str:
    head = _read(folder / ".git" / "HEAD").strip()
    if head.startswith("ref: "):
        name = head[5:]
        packed = re.search(rf"^([0-9a-f]{{40}}) {re.escape(name)}$", _read(folder / ".git" / "packed-refs"), re.M)
        head = _read(folder / ".git" / name).strip() or (packed[1] if packed else "")
    return head[:7]


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _readable(version: str) -> bool:
    from packaging.version import InvalidVersion, Version

    try:
        Version(version)
        return True
    except InvalidVersion:
        return False
