"""Reads a downloaded archive without writing anything, so that its hash is known before a file of it reaches the disk."""
from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath

from ..hub import unpacking

_WINDOWS_NAME = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.I)


class Unsafe(Exception):
    """The archive holds a name that could land outside its folder, or is far larger than it says."""


def read_archive(raw: bytes, whole: bool = False) -> dict[str, bytes]:
    """The files by their path. Unless `whole`, one folder around everything, as GitHub adds it, is taken off."""
    try:
        inside = unpacking.files_in(raw)
    except unpacking.TooLarge:
        raise Unsafe("too large") from None
    names = [_safe(name) for name in inside]
    top = names[0].parts[0] if names and not whole and len({name.parts[0] for name in names}) == 1 and all(len(name.parts) > 1 for name in names) else None
    return {str(name.relative_to(top) if top else name): body for name, body in zip(names, inside.values())}


def contents_of(files: dict[str, bytes]) -> str:
    """One hash over every path and what it holds. GitHub may pack the same files into different bytes; this stays the same."""
    return combined({name: hashlib.sha256(data).hexdigest() for name, data in files.items()})


def combined(hashes: dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{name}\0{hashes[name]}\n" for name in sorted(hashes)).encode()).hexdigest()


def _safe(name: str) -> PurePosixPath:
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or not path.parts or any(part == ".." or ":" in part or part != part.rstrip(". ") or _WINDOWS_NAME.match(part) for part in path.parts):
        raise Unsafe(name)
    return path
