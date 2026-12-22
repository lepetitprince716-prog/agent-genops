from __future__ import annotations

import json
import os
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

Role = Literal["title", "text"]


class FontsMissing(RuntimeError):
    pass


@dataclass(frozen=True)
class Font:
    id: str
    name: str
    file: str
    download_url: str
    bytes: int
    sha256: str
    languages: list[str]
    layouts: dict[str, dict[Role, int]]


@lru_cache(maxsize=1)
def catalogue() -> tuple[Font, ...]:
    entries = json.loads((Path(__file__).parent / "fonts.json").read_text(encoding="utf-8"))["fonts"]
    return tuple(Font(**{key: entry[key] for key in Font.__dataclass_fields__}) for entry in entries)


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
        for tag, _, offset, length in struct.iter_unpack(
            ">4sIII", file.read(16 * struct.unpack_from(">H", head, 4)[0])
        ):
            if tag == b"cmap":
                file.seek(offset)
                data = file.read(length)
                break
        else:
            raise ValueError(f"{path.name} has no character table")
    tables = [
        struct.unpack_from(">HHI", data, 4 + 8 * index)
        for index in range(struct.unpack_from(">H", data, 2)[0])
    ]
    unicode = [offset for platform, encoding, offset in tables if (platform, encoding) in
               ((3, 10), (3, 1), (0, 3), (0, 4), (0, 6))]
    return tuple(span for offset in unicode for span in _covered(data, offset))


def missing_characters(path: str | os.PathLike, text: str) -> str:
    """The characters of `text` that the font at `path` cannot draw, each once."""
    file = Path(path)
    spans = _coverage(file, file.stat().st_mtime_ns)
    wanted = dict.fromkeys(char for char in text if not char.isspace())
    return "".join(char for char in wanted if not any(ord(char) in span for span in spans))


@dataclass(frozen=True)
class Choice:
    path: Path
    name: str
    missing: str


def choose(
    layout: str, role: Role, text: str, fonts_dir: Path, wanted: str | None, language: str
) -> Choice:
    fonts = catalogue()
    if wanted is not None:
        match = next((font for font in fonts if wanted in (font.id, font.name)), None)
        if match is None:
            raise ValueError(
                f"There is no font called {wanted!r}. Choose one of: {', '.join(font.id for font in fonts)}"
            )
        ranked = [match]
    else:
        ranked = sorted(
            (font for font in fonts if role in font.layouts.get(layout, {})),
            key=lambda font: (language == "ja" and "ja" not in font.languages, font.layouts[layout][role]),
        )
    on_disk = {path.name: path for path in fonts_dir.rglob("*") if path.suffix.lower() in (".otf", ".ttf")}
    ready = [font for font in ranked if font.file in on_disk]
    if not ready and wanted is None:
        ready = [font for font in fonts if font.file in on_disk]
    if not ready:
        font = ranked[0]
        raise FontsMissing(
            f"The font {font.name} is needed. Download it from {font.download_url} "
            f"and put {font.file} into {fonts_dir}."
        )
    choices = [
        Choice(on_disk[font.file], font.name, missing_characters(on_disk[font.file], text)) for font in ready
    ]
    return min(choices, key=lambda choice: len(choice.missing))
