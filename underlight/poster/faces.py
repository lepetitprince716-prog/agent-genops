from __future__ import annotations

import json
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SCRIPTS = ("latin", "hans", "hant", "ja", "ko")


@dataclass(frozen=True)
class Face:
    """One font file. The Latin ones lie in `fonts/`; the others are fetched when somebody first writes in their script."""

    id: str
    voice: str
    scripts: tuple[str, ...]
    file: str
    name: str
    bytes: int = 0
    sha256: str = ""
    sources: tuple[dict[str, str], ...] = ()

    def path(self, folder: Path) -> Path:
        return folder / self.file if self.sources else HERE / "fonts" / self.file

    def ready(self, folder: Path) -> bool:
        path = self.path(folder)
        return path.is_file() and (not self.sources or path.stat().st_size == self.bytes)


@lru_cache(maxsize=1)
def _list() -> dict[str, Any]:
    return json.loads((HERE / "faces.json").read_text(encoding="utf-8"))


def voices() -> dict[str, Any]:
    return _list()["voices"]


@lru_cache(maxsize=1)
def faces() -> tuple[Face, ...]:
    return tuple(Face(**{**face, "scripts": tuple(face["scripts"]), "sources": tuple(face.get("sources", ()))}) for face in _list()["faces"])


def speaking(script: str, wanted: Iterable[str] = ()) -> list[Face]:
    """What these voices need for a script, the small texts' face included."""
    names = {*wanted, "plain"} if wanted else set(voices())
    return [face for face in faces() if face.voice in names and script in face.scripts]


def missing_letters(path: Path, text: str) -> str:
    """The characters the font at `path` cannot draw, each once."""
    spans = _coverage(path, path.stat().st_mtime_ns)
    wanted = dict.fromkeys(letter for letter in text if not letter.isspace())
    return "".join(letter for letter in wanted if not any(ord(letter) in span for span in spans))


def _covered(data: bytes, table: int) -> Iterable[range]:
    kind = struct.unpack_from(">H", data, table)[0]
    if kind == 12:
        count = struct.unpack_from(">I", data, table + 12)[0]
        for index in range(count):
            first, last, glyph = struct.unpack_from(">III", data, table + 16 + 12 * index)
            yield range(first + (glyph == 0), last + 1)
    elif kind == 4:
        twice = struct.unpack_from(">H", data, table + 6)[0]
        shape = f">{twice // 2}H"
        ends = struct.unpack_from(shape, data, table + 14)
        starts = struct.unpack_from(shape, data, table + 16 + twice)
        for first, last in zip(starts, ends):
            if last != 0xFFFF:
                yield range(first, last + 1)


@lru_cache(maxsize=32)
def _coverage(path: Path, stamp: int) -> tuple[range, ...]:
    with path.open("rb") as file:
        head = file.read(12)
        if head[:4] not in (b"OTTO", b"\0\1\0\0", b"true"):
            raise ValueError(f"{path.name} is not an OTF or TTF font")
        for tag, _, offset, length in struct.iter_unpack(">4sIII", file.read(16 * struct.unpack_from(">H", head, 4)[0])):
            if tag == b"cmap":
                file.seek(offset)
                data = file.read(length)
                break
        else:
            raise ValueError(f"{path.name} has no character table")
    tables = [struct.unpack_from(">HHI", data, 4 + 8 * index) for index in range(struct.unpack_from(">H", data, 2)[0])]
    unicode = [offset for platform, encoding, offset in tables if (platform, encoding) in ((3, 10), (3, 1), (0, 3), (0, 4), (0, 6))]
    return tuple(span for offset in unicode for span in _covered(data, offset))
