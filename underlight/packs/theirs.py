"""The packs a person installed themselves: which they are, in which version, and what is known about it. Only read, never touched."""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..hub import Call, parsing, paths, places
from ..machine import version_said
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
    return [known(path) for folder in _folders(call) if not folder.is_relative_to(home) for path in _in(folder) if _is_pack(path)]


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


def _in(folder: Path) -> list[Path]:
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def _is_pack(path: Path) -> bool:
    if path.name.startswith((".", "__")) or path.name.endswith(".disabled"):
        return False
    try:
        return path.is_dir() and (path / "__init__.py").is_file() and path.resolve() != places.PACK.resolve()
    except OSError:
        return False


def known(folder: Path) -> Theirs:
    text = parsing.text_in(folder / "pyproject.toml").split("[tool", 1)[0]
    name = named(text)
    return Theirs(folder, plain(name or re.sub(r"(-(main|master))?(@.*)?$", "", folder.name)), version_said(text), _commit(folder))


def named(project: str) -> str:
    """What a pack calls itself in its `pyproject.toml`: a few words in one line, or nothing."""
    name = re.search(r'''^name[ \t]*=[ \t]*["']([\w .-]{1,80})["']''', project, re.M)
    return name[1] if name else ""


def _commit(folder: Path) -> str:
    """The first signs of the commit that a cloned pack stands at."""
    git = folder / ".git"
    head = parsing.text_in(git / "HEAD").strip()
    if (branch := re.fullmatch(r"ref: (refs/[^\s:\\]{1,200})", head)) and not paths.whole(branch[1]):
        packed = re.search(rf"^(\w+) {re.escape(branch[1])}$", parsing.text_in(git / "packed-refs"), re.M)
        head = parsing.text_in(git / branch[1]).strip() or (packed[1] if packed else "")
    return head[:7] if re.fullmatch(r"[0-9a-f]{40,64}", head) else ""


def _readable(version: str) -> bool:
    from packaging.version import InvalidVersion, Version

    try:
        Version(version)
        return True
    except InvalidVersion:
        return False
