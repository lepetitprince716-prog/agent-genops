from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

_LONGEST = 100_000_000
_GGUF_SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
_GGUF_TEXT, _GGUF_LIST = 8, 9
READABLE = (".safetensors", ".sft", ".gguf")


@dataclass(frozen=True)
class Header:
    """What a model file says about itself in its first bytes: the size of every tensor, and its maker's notes."""

    sizes: dict[str, tuple[int, ...]]
    notes: dict[str, str] = field(default_factory=dict)


def read(path: Path) -> Header | None:
    """The header, or None when the file has none that can be believed. Files that could run code are never opened."""
    ending = path.suffix.lower()
    if ending not in READABLE:
        return None
    try:
        with path.open("rb") as file:
            return _gguf(file) if ending == ".gguf" else _safetensors(file, path.stat().st_size)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, struct.error, MemoryError):
        return None


def _safetensors(file: BinaryIO, size: int) -> Header | None:
    (length,) = struct.unpack("<Q", file.read(8))
    if not 2 <= length <= min(_LONGEST, size - 8):
        return None
    told: dict[str, Any] = json.loads(file.read(length))
    notes = told.pop("__metadata__", None) or {}
    sizes = {name: tuple(entry["shape"]) for name, entry in told.items()}
    return Header(sizes, {str(key): value for key, value in notes.items() if isinstance(value, str)})


def _gguf(file: BinaryIO) -> Header | None:
    if file.read(4) != b"GGUF":
        return None
    version, tensors, pairs = struct.unpack("<IQQ", file.read(20))
    if version not in (2, 3) or tensors > 100_000 or pairs > 10_000:
        return None

    def number(form: str) -> int:
        return struct.unpack(form, file.read(struct.calcsize(form)))[0]

    def text() -> str:
        length = number("<Q")
        if length > _LONGEST:
            raise ValueError("a text longer than a header may be")
        return file.read(length).decode("utf-8", "replace")

    def value(kind: int) -> Any:
        if kind == _GGUF_TEXT:
            return text()
        if kind == _GGUF_LIST:
            inside, count = number("<I"), number("<Q")
            if inside == _GGUF_TEXT:
                for _ in range(min(count, 1_000_000)):
                    file.seek(number("<Q"), 1)
            else:
                file.seek(_GGUF_SIZES[inside] * count, 1)
            return None
        return file.read(_GGUF_SIZES[kind])

    notes = {name: told for _ in range(pairs) for name in [text()] for told in [value(number("<I"))] if isinstance(told, str)}
    sizes: dict[str, tuple[int, ...]] = {}
    for _ in range(tensors):
        name, count = text(), number("<I")
        if count > 8:
            return None
        sizes[name] = tuple(reversed([number("<Q") for _ in range(count)]))
        number("<I"), number("<Q")
    return Header(sizes, notes)
