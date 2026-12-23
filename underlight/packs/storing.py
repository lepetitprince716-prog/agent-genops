"""Fetches what a pack needs and lays it beside what is there. Nothing in the store is ever changed or taken away."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path

from ..hub import Repair, Trouble, nearest
from . import at_start
from .archive import Unsafe, contents_of, read_archive
from .offers import Offer, Wheel

log = logging.getLogger("underlight")
Report = Callable[[int], None]
"""Called with the bytes that arrived since the last call. It may raise to stop."""
Moved = Callable[[str], None]
"""Called with the new place when the rest comes from another."""


def keep_pack(home: Path, offer: Offer, report: Report, moved: Moved = lambda host: None) -> None:
    folder = home / offer.path
    if at_start.whole(folder):
        return
    packed = _download(home, f"{offer.id}-{offer.version}.zip", offer.url, offer.bytes, lambda path: contents_of(_packed(path)) == offer.contents, offer, report, moved)
    files = _packed(packed)
    away = _empty_beside(folder.parent)
    for name, data in files.items():
        path = away / folder.name / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (away / at_start.FILES).write_text(json.dumps({name: hashlib.sha256(data).hexdigest() for name, data in files.items()}), encoding="utf-8")
    _settle(away, folder.parent)
    packed.unlink()


def keep_wheel(home: Path, wheel: Wheel, offer: Offer, report: Report, moved: Moved = lambda host: None) -> None:
    folder = home / "python" / wheel.folder
    if folder.is_dir():
        return
    packed = _download(home, wheel.file, wheel.url, wheel.bytes, wheel.sha256, offer, report, moved)
    away = _empty_beside(folder)
    for name, data in _packed(packed, whole=True).items():
        parts = name.split("/")
        if parts[0].endswith(".data"):
            if parts[1] not in ("purelib", "platlib"):
                continue
            parts = parts[2:]
        path = away.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    _settle(away, folder)
    packed.unlink()


def _packed(path: Path, whole: bool = False) -> dict[str, bytes]:
    try:
        return read_archive(path.read_bytes(), whole)
    except (Unsafe, zipfile.BadZipFile) as reason:
        log.warning("%s was not unpacked: %s", path.name, reason)
        return {}


def _download(home: Path, name: str, url: str, size: int, proof: nearest.Proof, offer: Offer, report: Report, moved: Moved) -> Path:
    target, before = home / "arriving" / name, 0

    def arrived(done: int, _doing: str) -> None:
        nonlocal before
        report(done - before)
        before = done

    try:
        nearest.fetch(nearest.also(url), target, size, proof, arrived, moved)
    except nearest.Stopped as stopped:
        if stopped.damaged:
            raise Trouble("pack_not_as_tried", pack=offer.name) from None
        raise Trouble("pack_did_not_arrive", Repair("add_pack", {"pack": offer.id}), pack=offer.name, address=url, folder=str(target.parent)) from None
    return target


def _empty_beside(folder: Path) -> Path:
    away = folder.with_name(folder.name + ".part")
    if away.exists():
        shutil.rmtree(away)
    away.mkdir(parents=True)
    return away


def _settle(away: Path, folder: Path) -> None:
    if folder.exists():
        number = 2
        while folder.with_name(f"{folder.name}.changed-{number}").exists():
            number += 1
        os.rename(folder, folder.with_name(f"{folder.name}.changed-{number}"))
    os.rename(away, folder)
