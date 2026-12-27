"""Which Python packages a set of packs adds to those ComfyUI has. Ours can only add: where ComfyUI has one, it has to do."""
from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

from ..hub import Trouble
from .offers import Offer, this_python, wheels

Have = Callable[[str], str]
"""The version of a package that ComfyUI has, or empty."""


def needed(home: Path, offer: Offer, present: Iterable[str], have: Have | None = None, has_module: Callable[[str], bool] | None = None) -> list[str]:
    """The folders below `python` that this pack uses. `present` are those of the other packs in the set: one of each package has to do for all."""
    if not offer.needs:
        return []
    have, has_module = have or _without(home / "python"), has_module or _module_without(home / "python")
    lock = offer.python.get(this_python()) if os.name == "nt" else None
    if lock is None:
        raise Trouble("pack_not_for_this_python", pack=offer.name, python=this_python())
    for name, wanted in lock["expects"].items():
        _must_fit(offer, name, have(name), wanted)
    shared = {folder.rsplit("-", 2)[0]: folder for folder in present}
    folders = []
    for entry in lock["wheels"]:
        wheel = wheels()[entry["file"]]
        if version := have(wheel.name):
            _must_fit(offer, wheel.name, version, entry["range"])
        elif wheel.module and has_module(wheel.module):
            continue
        elif wheel.name in shared:
            if not fits(shared[wheel.name].rsplit("-", 2)[1], entry["range"]):
                raise Trouble("packs_disagree", pack=offer.name, package=wheel.name)
            folders.append(shared[wheel.name])
        else:
            folders.append(wheel.folder)
    return folders


def fits(version: str, wanted: str) -> bool:
    from packaging.specifiers import SpecifierSet

    return SpecifierSet(wanted).contains(version, prereleases=True)


def _must_fit(offer: Offer, name: str, version: str, wanted: str) -> None:
    if not version:
        raise Trouble("pack_needs_package", pack=offer.name, package=name)
    if not fits(version, wanted):
        raise Trouble("pack_needs_other_version", pack=offer.name, package=name, version=version, wanted=wanted)


def _without(ours: Path) -> Have:
    versions = {}
    for found in importlib.metadata.distributions(path=[entry for entry in sys.path if not _inside(entry, ours)]):
        if name := found.metadata["Name"]:
            versions.setdefault(re.sub(r"[-_.]+", "-", name).lower(), found.version)
    return lambda name: versions.get(name, "")


def _module_without(ours: Path) -> Callable[[str], bool]:
    from importlib.machinery import PathFinder

    path = [entry for entry in sys.path if not _inside(entry, ours)]
    return lambda name: PathFinder.find_spec(name, path) is not None


def _inside(entry: str, ours: Path) -> bool:
    return Path(entry or ".").resolve().is_relative_to(ours.resolve())
