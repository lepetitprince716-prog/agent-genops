from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

ENDINGS = (".png", ".webp", ".jpg", ".jpeg")
_LONGEST = 8_000_000
_BLOCKS = 400


@dataclass(frozen=True)
class Written:
    """The texts a picture file carries, by name, and its size in pixels. The picture itself is not decoded."""

    texts: dict[str, str] = field(default_factory=dict)
    width: int = 0
    height: int = 0


def read(path: Path) -> Written:
    """What is written in the file. A block that lies about its length, or is far too long, is passed over."""
    try:
        with path.open("rb") as file:
            start = file.read(12)
            if start.startswith(b"\x89PNG\r\n\x1a\n"):
                file.seek(8)
                return _png(file)
            if start.startswith(b"RIFF") and start[8:] == b"WEBP":
                return _webp(file)
            if start.startswith(b"\xff\xd8"):
                file.seek(2)
                return _jpeg(file)
    except (OSError, ValueError, struct.error, zlib.error, MemoryError):
        pass
    return Written()


def _png(file: BinaryIO) -> Written:
    texts: dict[str, str] = {}
    width = height = 0
    for _ in range(_BLOCKS):
        head = file.read(8)
        if len(head) < 8:
            break
        length, kind = struct.unpack(">I4s", head)
        if kind == b"IHDR":
            width, height = struct.unpack(">II", file.read(8))
            length -= 8
        elif kind in (b"IDAT", b"IEND"):
            break
        elif kind in (b"tEXt", b"zTXt", b"iTXt") and length <= _LONGEST:
            body = file.read(length)
            if len(body) < length:
                break
            length = 0
            try:
                name, _, rest = body.partition(b"\0")
                texts.setdefault(name.decode("latin-1"), _png_text(kind, rest))
            except (ValueError, zlib.error, IndexError):
                pass
        file.seek(length + 4, 1)
    return Written(texts, width, height)


def _png_text(kind: bytes, rest: bytes) -> str:
    if kind == b"tEXt":
        # The standard says Latin-1. Many programs write UTF-8 all the same.
        return _either(rest)
    if kind == b"zTXt":
        return _either(_unpacked(rest[1:]))
    packed, rest = rest[0], rest[2:]
    _, _, rest = rest.partition(b"\0")
    _, _, rest = rest.partition(b"\0")
    return (_unpacked(rest) if packed else rest).decode("utf-8", "replace")


def _unpacked(body: bytes) -> bytes:
    tool = zlib.decompressobj()
    text = tool.decompress(body, _LONGEST)
    if tool.unconsumed_tail:
        raise ValueError("a text that grows without end")
    return text


def _either(body: bytes) -> str:
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("latin-1")


def _webp(file: BinaryIO) -> Written:
    texts: dict[str, str] = {}
    width = height = 0
    for _ in range(_BLOCKS):
        head = file.read(8)
        if len(head) < 8:
            break
        kind, length = head[:4], struct.unpack("<I", head[4:])[0]
        jump = length + (length & 1)
        if kind in (b"VP8X", b"VP8 ", b"VP8L") and not width:
            body = file.read(min(length, 10))
            jump -= len(body)
            width, height = _webp_size(kind, body)
        elif kind == b"EXIF" and length <= _LONGEST:
            texts = _exif(file.read(length))
            jump -= length
        file.seek(jump, 1)
    return Written(texts, width, height)


def _webp_size(kind: bytes, body: bytes) -> tuple[int, int]:
    if len(body) < 10:
        return 0, 0
    if kind == b"VP8X":
        return int.from_bytes(body[4:7], "little") + 1, int.from_bytes(body[7:10], "little") + 1
    if kind == b"VP8 ":
        across, down = struct.unpack("<HH", body[6:10])
        return across & 0x3FFF, down & 0x3FFF
    bits = int.from_bytes(body[1:5], "little")
    return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1


def _jpeg(file: BinaryIO) -> Written:
    texts: dict[str, str] = {}
    width = height = 0
    for _ in range(_BLOCKS):
        mark = file.read(2)
        if len(mark) < 2 or mark[0] != 0xFF or mark[1] in (0xD9, 0xDA):
            break
        length = struct.unpack(">H", file.read(2))[0] - 2
        if length < 0:
            break
        if mark[1] == 0xE1:
            body = file.read(length)
            if body.startswith(b"Exif\0\0"):
                texts = {**texts, **_exif(body)}
        elif 0xC0 <= mark[1] <= 0xCF and mark[1] not in (0xC4, 0xC8, 0xCC):
            body = file.read(length)
            if len(body) >= 5:
                height, width = struct.unpack(">HH", body[1:5])
        else:
            file.seek(length, 1)
    return Written(texts, width, height)


_COMMENT, _DETAILS = 0x9286, 0x8769
_NAMED = {0x010E: "description", 0x010F: "maker", 0x0110: "model", 0x0131: "software"}


def _exif(body: bytes) -> dict[str, str]:
    from PIL import Image

    tags = Image.Exif()
    try:
        tags.load(body if body.startswith(b"Exif\0\0") else b"Exif\0\0" + body)
        found = {_NAMED[tag]: value for tag, value in tags.items() if tag in _NAMED and isinstance(value, str)}
        comment = tags.get_ifd(_DETAILS).get(_COMMENT)
    except Exception:  # noqa: BLE001 - Pillow raises what it likes on a damaged block
        return {}
    texts: dict[str, str] = {}
    for name, value in found.items():
        # ComfyUI writes "prompt:{...}" and "workflow:{...}" into whichever of these fields is free.
        key, _, rest = value.partition(":")
        texts.update({key: rest} if key in ("prompt", "workflow", "underlight") else {name: value})
    if isinstance(comment, bytes):
        texts["parameters"] = _comment(comment[:8], comment[8:]).strip("\ufeff\0 ")
    return texts


def _comment(kind: bytes, words: bytes) -> str:
    if not kind.startswith(b"UNICODE"):
        return words.decode("utf-8", "replace")
    # Programs write either byte first and do not say which. The settings behind the words are plain letters, and one of their two bytes is 0.
    return words.decode("utf-16-be" if words[::2].count(0) >= words[1::2].count(0) else "utf-16-le", "replace")
