"""Fetches what a pack needs and lays it beside what is there. Nothing in the store is ever changed or taken away."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

from ..hub import Repair, Trouble
from . import at_start
from .archive import Unsafe, contents_of, read_archive
from .offers import Offer, Wheel

log = logging.getLogger("underlight")
Report = Callable[[int], None]
"""Called with the bytes that arrived since the last call. It may raise to stop."""


def keep_pack(home: Path, offer: Offer, report: Report) -> None:
    folder = home / offer.path
    if at_start.whole(folder):
        return
    try:
        files = read_archive(_download(offer.url, offer.bytes, offer, report))
    except (Unsafe, zipfile.BadZipFile) as reason:
        log.warning("the archive of %s was not unpacked: %s", offer.id, reason)
        files = {}
    if contents_of(files) != offer.contents:
        raise Trouble("pack_not_as_tried", pack=offer.name)
    away = _empty_beside(folder.parent)
    for name, data in files.items():
        path = away / folder.name / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (away / at_start.FILES).write_text(json.dumps({name: hashlib.sha256(data).hexdigest() for name, data in files.items()}), encoding="utf-8")
    _settle(away, folder.parent)


def keep_wheel(home: Path, wheel: Wheel, offer: Offer, report: Report) -> None:
    folder = home / "python" / wheel.folder
    if folder.is_dir():
        return
    raw = _download(wheel.url, wheel.bytes, offer, report)
    if hashlib.sha256(raw).hexdigest() != wheel.sha256:
        raise Trouble("pack_not_as_tried", pack=offer.name)
    away = _empty_beside(folder)
    for name, data in read_archive(raw, whole=True).items():
        parts = name.split("/")
        if parts[0].endswith(".data"):
            if parts[1] not in ("purelib", "platlib"):
                continue
            parts = parts[2:]
        path = away.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    _settle(away, folder)


def _download(url: str, size: int, offer: Offer, report: Report) -> bytes:
    raw = bytearray()
    for tries_left in (2, 1, 0):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "underlight", **({"Range": f"bytes={len(raw)}-"} if raw else {})})
            with urllib.request.urlopen(request, timeout=30) as answer:
                if raw and answer.status != 206:
                    raw.clear()
                while block := answer.read(1 << 18):
                    raw += block
                    report(len(block))
                    if len(raw) > size + (1 << 20):
                        raise Trouble("pack_not_as_tried", pack=offer.name)
            if len(raw) >= size or "codeload" in url:
                return bytes(raw)
        except urllib.error.HTTPError as error:
            log.warning("%s answered %s", url, error.code)
            if error.code in (401, 403, 404, 410, 451):
                break
            raw.clear()
        except OSError as error:
            log.warning("%s: %s", url, error)
            if getattr(error, "errno", None) == 28:
                raise Trouble("pack_no_space", pack=offer.name) from None
        if not tries_left:
            break
    raise Trouble("pack_did_not_arrive", Repair("add_pack", {"pack": offer.id}), pack=offer.name)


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
