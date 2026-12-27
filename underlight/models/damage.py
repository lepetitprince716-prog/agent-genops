from __future__ import annotations

import json
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

from ..hub import Call, nearest
from ..machine import shown
from .model_list import catalogue, files
from .folders import index, look_up

Damage = Literal["cut_short", "wrong_size", "unreadable", "wrong_hash"]

_sound: dict[tuple[str, int, int], bool] = {}


def check_model_files(call: Call, hashes: bool = False) -> list[dict[str, Any]]:
    """Model files that are cut short or damaged: their place, what is wrong, and the model to get ready again when we know it.

    Reads sizes and headers only. `hashes` also reads every file of our list from end to end, which takes minutes.
    """
    known = index(call, (kind for kind in call.places.models if kind not in ("configs", "datasets")))
    listed = {(file["folder"], file["name"].lower()): file for file in catalogue()["files"].values()}
    lying = {path: (listed.get((kind, name)), size) for kind, names in known.items() for name, found in names.items() for path, size in found}
    with ThreadPoolExecutor(8) as pool:
        damage = pool.map(lambda entry: _damage(entry[0], entry[1][1], entry[1][0], hashes), lying.items())
    return [
        {"file": path.name, "place": shown(path.parent), "path": path, "damage": what, "bytes": size, "expected": file and file["bytes"], "model": file and _of(file["id"])}
        for (path, (file, size)), what in zip(lying.items(), damage) if what
    ]


def half_there(call: Call, bundle: str) -> tuple[int, int] | None:
    """The bytes that came and the bytes that belong to it, when all this model lacks are the ends of files."""
    wanted = files(bundle)
    known = index(call, (file["folder"] for file in wanted))
    cut = [(path, file["bytes"]) for file in wanted for path, whole in [look_up(known, file)] if not whole]
    came = [path.stat().st_size if path else 0 for path, _ in cut]
    if not cut or any(not size or size >= whole or _header_is_sound(path, size) for (path, whole), size in zip(cut, came)):
        return None
    return sum(came), sum(whole for _, whole in cut)


def _of(file: str) -> str:
    """The smallest model or style this file belongs to."""
    known = {**catalogue()["bundles"], **catalogue()["styles"]}
    return min((entry for entry in known.values() if file in entry["files"]), key=lambda entry: len(entry["files"]))["id"]


def _damage(path: Path, size: int, file: dict[str, Any] | None, hashes: bool) -> Damage | None:
    if file and size != file["bytes"]:
        return "cut_short" if size < file["bytes"] else "wrong_size"
    try:
        stamp = (str(path), size, os.stat(path).st_mtime_ns)
        if stamp not in _sound:
            _sound[stamp] = _header_is_sound(path, size)
        if not _sound[stamp]:
            return "unreadable" if file else "cut_short"
        if hashes and file and nearest.hash_of(path) != file["sha256"]:
            return "wrong_hash"
    except OSError:
        return None
    return None


def _header_is_sound(path: Path, size: int) -> bool:
    kind = path.suffix.lower()
    if kind in (".safetensors", ".sft"):
        with path.open("rb") as file:
            length = int.from_bytes(file.read(8), "little")
            if size < 8 or length > min(size - 8, 100_000_000):
                return False
            try:
                header = json.loads(file.read(length))
                last = max((entry["data_offsets"][1] for name, entry in header.items() if name != "__metadata__"), default=0)
            except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                return False
        return 8 + length + last == size
    if kind in (".pth", ".pt", ".ckpt"):
        with path.open("rb") as file:
            start = file.read(4)
        return zipfile.is_zipfile(path) if start[:2] == b"PK" else start[:1] == b"\x80"
    if kind == ".gguf":
        with path.open("rb") as file:
            return file.read(4) == b"GGUF"
    return True
