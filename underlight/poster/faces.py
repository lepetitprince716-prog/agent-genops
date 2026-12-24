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
    """One font file. It is fetched when somebody first needs it, but for `ours`, which lie in the pack, cut to Latin letters; `lacks` are those of them its makers never drew. `weight` sets a variable font, 0 leaves it as it is. `whole` ones set Latin letters and digits themselves. `packed` is where its bytes lie in the archive at its sources, first and how many."""

    id: str
    voice: str
    scripts: tuple[str, ...]
    file: str
    name: str
    bytes: int
    sha256: str
    sources: tuple[dict[str, str], ...]
    weight: int = 0
    whole: bool = False
    ours: bool = False
    lacks: str = ""
    packed: tuple[int, int] | None = None

    def path(self, folder: Path) -> Path:
        return (HERE / "files" if self.ours else folder) / self.file

    def ready(self, folder: Path) -> bool:
        if self.ours:
            return True
        path = self.path(folder)
        return path.is_file() and path.stat().st_size == self.bytes


@lru_cache(maxsize=1)
def _list() -> dict[str, Any]:
    return json.loads((HERE / "faces.json").read_text(encoding="utf-8"))


def voices() -> dict[str, Any]:
    return _list()["voices"]


OF_THIS_COMPUTER = ("here", "here_plain")
"""The voices whose typefaces the system brings along. `type.js` names them; nothing is ever fetched for them."""


@lru_cache(maxsize=1)
def faces() -> tuple[Face, ...]:
    return tuple(Face(**{**face, "scripts": tuple(face["scripts"]), "sources": tuple(face["sources"]), "packed": tuple(face["packed"]) if "packed" in face else None}) for face in _list()["faces"])


def speaking(script: str, wanted: Iterable[str] = ()) -> list[Face]:
    """What these voices need for a script, with the Latin letters beside it and the face of the small texts."""
    names = {*wanted, "plain"} if wanted else set(voices())
    return [face for face in faces() if face.voice in names and {script, "latin", "figures"} & {*face.scripts}]


def script_of(text: str, language: str = "") -> str:
    """The script of these words, as `words.js` tells it."""
    if any("\uac00" <= letter <= "\ud7af" or "\u3130" <= letter <= "\u318f" for letter in text):
        return "ko"
    if any("\u3041" <= letter <= "\u30ff" for letter in text):
        return "ja"
    known = {"ja": "ja", "zh-Hant": "hant"}.get(language, "hans")
    han = [letter for letter in text if "\u3400" <= letter <= "\u9fff"]
    if not han:
        return known if any("\u3000" <= letter <= "\u3040" or "\uff00" <= letter <= "\uffef" for letter in text) else "latin"
    lean = sum(_in(letter, "gb2312") - _in(letter, "big5") for letter in han)
    if not lean:
        return known
    return "ja" if language == "ja" else "hans" if lean > 0 else "hant"


def _in(letter: str, standard: str) -> bool:
    try:
        letter.encode(standard)
        return True
    except UnicodeEncodeError:
        return False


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
