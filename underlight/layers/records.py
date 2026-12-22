from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .cursor import Cursor
from .model import MAX_NAME, MAX_OFFSET, MAX_SIDE, PsdError

_SIGNATURES = (b"8BIM", b"8B64")

TEXT_KEYS = {b"TySh", b"tySh"}
SMART_KEYS = {b"SoLd", b"SoLE", b"PlLd", b"plLd"}
FILL_KEYS = {b"SoCo", b"GdFl", b"PtFl", b"vscg"}
ADJUSTMENT_KEYS = {
    b"brit", b"levl", b"curv", b"expA", b"vibA", b"hue ", b"hue2", b"blnc", b"blwh",
    b"phfl", b"mixr", b"clrL", b"nvrt", b"post", b"thrs", b"grdm", b"selc",
}  # fmt: skip
EFFECT_KEYS = {b"lfx2", b"lmfx", b"lrFX"}
VECTOR_MASK_KEYS = {b"vmsk", b"vsms"}


@dataclass(frozen=True)
class Rect:
    top: int
    left: int
    bottom: int
    right: int

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def width(self) -> int:
        return self.right - self.left


@dataclass(frozen=True)
class Mask:
    rect: Rect
    default: int
    relative: bool
    disabled: bool
    inverted: bool
    rendered: bool
    softened: bool


@dataclass(frozen=True)
class Record:
    name: str
    rect: Rect
    channels: dict[int, Cursor]
    key: bytes
    opacity: int
    clipped: bool
    visible: bool
    mask: Mask | None
    plain_ranges: bool
    blocks: dict[bytes, bytes]

    @property
    def section_kind(self) -> int:
        data = self.blocks.get(b"lsct") or self.blocks.get(b"lsdk") or b""
        return int.from_bytes(data[:4], "big") if len(data) >= 4 else 0


def _rect(cursor: Cursor) -> Rect:
    top, left, bottom, right = cursor.unpack(">4i")
    # Photoshop writes a bottom edge one above the top for some layers without pixels.
    rect = Rect(top, left, max(top, bottom), max(left, right))
    if max(rect.height, rect.width) > MAX_SIDE:
        raise PsdError("a layer has impossible bounds")
    if max(abs(rect.top), abs(rect.left)) > MAX_OFFSET:
        raise PsdError("a layer is impossibly far from the canvas")
    return rect


def _mask(cursor: Cursor) -> Mask | None:
    if cursor.left < 18:
        return None
    rect = _rect(cursor)
    default, flags = cursor.unpack(">2B")
    return Mask(
        rect, default, bool(flags & 1), bool(flags & 2), bool(flags & 4), bool(flags & 8),
        bool(flags & 16),
    )  # fmt: skip


def read_blocks(cursor: Cursor) -> dict[bytes, bytes]:
    blocks: dict[bytes, bytes] = {}
    while cursor.left >= 12:
        signature = cursor.take(4)
        # Some programs pad a block to four bytes without counting the padding.
        for _ in range(3):
            if signature in _SIGNATURES or not cursor.left:
                break
            signature = signature[1:] + cursor.take(1)
        if signature not in _SIGNATURES:
            raise PsdError("the extra data of a layer is damaged")
        key = cursor.take(4)
        size = cursor.u32()
        blocks[key] = cursor.take(size)
        cursor.take(min(size % 2, cursor.left))
    return blocks


def _name(blocks: dict[bytes, bytes], legacy: bytes) -> str:
    data = blocks.get(b"luni", b"")
    units = int.from_bytes(data[:4], "big") if len(data) >= 4 else -1
    if 0 <= units * 2 <= len(data) - 4:
        name = data[4 : 4 + min(units, MAX_NAME) * 2].decode("utf-16-be", "replace")
    else:
        name = legacy.decode("mac_roman")
    return name.rstrip("\0").replace("\0", " ")


def _record(cursor: Cursor) -> tuple[list[tuple[int, int]], dict[str, Any]]:
    rect = _rect(cursor)
    (count,) = cursor.unpack(">H")
    if count > 60:
        raise PsdError("a layer has too many channels")
    channels = [cursor.unpack(">hI") for _ in range(count)]
    if cursor.take(4) != b"8BIM":
        raise PsdError("a layer record is damaged")
    key = cursor.take(4)
    opacity, clipping, flags, _ = cursor.unpack(">4B")
    extra = cursor.section(cursor.u32())
    mask = _mask(extra.section(extra.u32()))
    ranges = extra.take(extra.u32())
    legacy = extra.pascal(4)
    blocks = read_blocks(extra)
    fields = dict(
        name=_name(blocks, legacy),
        rect=rect,
        key=key,
        opacity=opacity,
        clipped=bool(clipping),
        visible=not flags & 2,
        mask=mask,
        plain_ranges=all(
            ranges[i : i + 4] == b"\0\0\xff\xff" for i in range(0, len(ranges) // 4 * 4, 4)
        ),
        blocks=blocks,
    )
    return channels, fields


def read_records(cursor: Cursor) -> list[Record]:
    """Layer records from the bottom up, each with the byte range of its channels."""
    if cursor.left < 2:
        return []
    (count,) = cursor.unpack(">h")
    parsed = [_record(cursor) for _ in range(abs(count))]
    return [
        Record(channels={number: cursor.section(size) for number, size in channels}, **fields)
        for channels, fields in parsed
    ]
