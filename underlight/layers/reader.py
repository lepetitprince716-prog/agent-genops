from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Union

import numpy as np

from . import packbits
from .blend import PASS_THROUGH, PSD_KEYS
from .cursor import Cursor
from .model import MAX_SIDE, Document, Group, Layer, Node, PsdError, Remark
from .records import (
    ADJUSTMENT_KEYS,
    EFFECT_KEYS,
    FILL_KEYS,
    SMART_KEYS,
    TEXT_KEYS,
    VECTOR_MASK_KEYS,
    Record,
    Rect,
    read_blocks,
    read_records,
)

DEFAULT_MAX_BYTES = 8 << 30
_MAX_LEVELS = 64
_MODES = {0: "bitmap", 1: "grayscale", 2: "indexed", 4: "CMYK", 7: "multichannel", 8: "duotone", 9: "Lab"}  # fmt: skip
_BLEND_NAMES = {key: name for name, key in PSD_KEYS.items()}


class _Unsupported(Exception):
    pass


@dataclass(frozen=True)
class _Missing:
    clipped: bool


@dataclass
class _Folder:
    record: Record | None
    path: str
    items: list[Union[Node, _Missing]] = field(default_factory=list)


class _Budget:
    def __init__(self, limit: int) -> None:
        self.left = limit

    def spend(self, count: int) -> None:
        self.left -= count
        if self.left < 0:
            raise PsdError("the layers need more memory than allowed; raise max_bytes to read them")


@dataclass(frozen=True)
class _Packed:
    method: int
    counts: bytes
    data: Cursor

    def plane(self, rect: Rect) -> np.ndarray:
        height, width = rect.height, rect.width
        if self.method == 0:
            spare = self.data.left == height * (width + 1) and width % 2
            stride = width + 1 if spare else width
            data = np.frombuffer(self.data.take(height * stride), np.uint8)
            return data.reshape(height, stride)[:, :width]
        counts = np.frombuffer(self.counts, ">u2").astype(np.int64)
        packed = np.frombuffer(self.data.take(int(counts.sum())), np.uint8)
        try:
            return packbits.decode(packed, counts, width)
        except packbits.PackBitsError as error:
            raise PsdError(str(error)) from error


def _plane(cursor: Cursor, rect: Rect) -> np.ndarray:
    (method,) = cursor.unpack(">H")
    if method in (2, 3):
        raise _Unsupported("ZIP-compressed pixels")
    if method not in (0, 1):
        raise PsdError(f"unknown compression method {method}")
    counts = cursor.take(2 * rect.height) if method == 1 else b""
    return _Packed(method, counts, cursor).plane(rect)


class _LayerReader:
    def __init__(self, unsupported: str | None, max_bytes: int) -> None:
        self.unsupported = unsupported
        self.budget = _Budget(max_bytes)
        self.skipped: list[Remark] = []
        self.notes: list[Remark] = []

    def read(self, records: Sequence[Record]) -> tuple[Node, ...]:
        stack = [_Folder(None, "")]
        for record in reversed(records):
            path = f"{stack[-1].path} / {record.name}" if stack[-1].path else record.name
            kind = record.section_kind
            if kind in (1, 2):
                if len(stack) > _MAX_LEVELS:
                    raise PsdError("groups are nested too deep")
                stack.append(_Folder(record, path))
            elif kind == 3:
                if len(stack) == 1:
                    raise PsdError("a group ends without a start")
                folder = stack.pop()
                stack[-1].items.append(self._group(folder))
            else:
                stack[-1].items.append(self._layer(record, path))
        if len(stack) != 1:
            raise PsdError("a group is not closed")
        return self._settled(stack[0])

    def _layer(self, record: Record, path: str) -> Layer | _Missing:
        try:
            self._refuse_unsupported(record)
            return self._raster(record, path)
        except _Unsupported as reason:
            self.skipped.append(Remark(path, str(reason)))
            return _Missing(record.clipped)

    def _refuse_unsupported(self, record: Record) -> None:
        keys = record.blocks.keys()
        for group, reason in (
            (TEXT_KEYS, "text layer"),
            (SMART_KEYS, "smart object"),
            (FILL_KEYS, "fill or shape layer"),
            (ADJUSTMENT_KEYS, "adjustment layer"),
        ):
            if keys & group:
                raise _Unsupported(reason)
        if self.unsupported:
            raise _Unsupported(self.unsupported)
        if keys & VECTOR_MASK_KEYS and not (record.mask and record.mask.rendered):
            raise _Unsupported("vector mask")

    def _raster(self, record: Record, path: str) -> Layer:
        rect = record.rect
        height, width = rect.height, rect.width
        if height == 0 or width == 0:
            height = width = 0
        elif not {0, 1, 2} <= record.channels.keys():
            raise _Unsupported("colour channels are missing")
        self.budget.spend(height * width * 4)
        planes = []
        if height:
            for channel in (0, 1, 2, -1):
                data = record.channels.get(channel)
                planes.append(np.uint8(255) if data is None else _plane(data, rect))
        pixels = np.empty((height, width, 4), np.uint8)
        for index, plane in enumerate(planes):
            pixels[..., index] = plane
        blend, opacity = self._appearance(record, path)
        if height and (mask := self._mask(record, path)) is not None:
            pixels[..., 3] = _masked(pixels[..., 3], mask, rect)
        lock = int.from_bytes(record.blocks.get(b"lspf", b"")[:4], "big")
        return Layer(
            name=record.name,
            pixels=pixels,
            x=rect.left if height else 0,
            y=rect.top if height else 0,
            blend=blend,
            opacity=opacity,
            visible=record.visible,
            clipped=record.clipped,
            locked=bool(lock & 0x80000002),
        )

    def _appearance(self, record: Record, path: str) -> tuple[str, float]:
        blend = _BLEND_NAMES.get(record.key)
        if blend is None:
            blend = "normal"
            mode = record.key.decode("ascii", "replace").strip()
            self.notes.append(Remark(path, f"blend mode {mode!r} is not supported; read as normal"))
        opacity = self._opacity(record, path)
        self._note_ignored(record, path)
        if not record.plain_ranges:
            self.notes.append(Remark(path, "blend-if ranges were ignored"))
        return blend, opacity

    def _opacity(self, record: Record, path: str) -> float:
        fill = record.blocks.get(b"iOpa", b"\xff")[:1] or b"\xff"
        if fill != b"\xff":
            self.notes.append(Remark(path, "fill opacity was merged into opacity"))
        return record.opacity / 255 * (fill[0] / 255)

    def _note_ignored(self, record: Record, path: str) -> None:
        blocks = record.blocks
        if blocks.keys() & EFFECT_KEYS:
            self.notes.append(Remark(path, "layer effects were ignored"))
        if blocks.get(b"knko", b"\0")[:1] not in (b"", b"\0"):
            self.notes.append(Remark(path, "knockout was ignored"))
        if blocks.get(b"clbl", b"\1")[:1] == b"\0":
            self.notes.append(Remark(path, "clipped layers are blended with this layer as a group"))

    def _mask(self, record: Record, path: str) -> tuple[np.ndarray, Rect, int] | None:
        mask, data = record.mask, record.channels.get(-2)
        if mask is None or data is None:
            return None
        if mask.disabled:
            self.notes.append(Remark(path, "a disabled mask was dropped"))
            return None
        rect = mask.rect
        if mask.relative:
            top, left = rect.top + record.rect.top, rect.left + record.rect.left
            rect = Rect(top, left, top + rect.height, left + rect.width)
        self.budget.spend(rect.height * rect.width)
        if rect.height and rect.width:
            plane = _plane(data, rect)
        else:
            plane = np.empty((rect.height, rect.width), np.uint8)
        default = mask.default
        if mask.inverted:
            plane, default = 255 - plane, 255 - default
        self.notes.append(Remark(path, "the mask was merged into the pixels"))
        if mask.softened:
            self.notes.append(Remark(path, "mask density and feather were ignored"))
        return plane, rect, default

    def _group(self, folder: _Folder) -> Group:
        record = folder.record
        assert record is not None
        children = self._settled(folder)
        section = record.blocks.get(b"lsct") or record.blocks.get(b"lsdk") or b""
        key = section[8:12] if len(section) >= 12 else record.key
        blend = PASS_THROUGH if key == b"pass" else _BLEND_NAMES.get(key)
        if blend is None:
            blend = "normal"
            self.notes.append(Remark(folder.path, "group blend mode is not supported; read as normal"))
        if not self.unsupported:
            try:
                mask = self._mask(record, folder.path)
            except _Unsupported as reason:
                mask = None
                self.notes.append(Remark(folder.path, f"the group mask was ignored: {reason}"))
            if mask is not None:
                children = tuple(_mask_node(child, mask) for child in children)
        if record.blocks.keys() & VECTOR_MASK_KEYS:
            self.notes.append(Remark(folder.path, "the vector mask of the group was ignored"))
        if record.blocks.keys() & {b"artb", b"artd", b"abdd"}:
            self.notes.append(Remark(folder.path, "the artboard was read as a group"))
        self._note_ignored(record, folder.path)
        return Group(
            name=record.name,
            children=children,
            opacity=self._opacity(record, folder.path),
            visible=record.visible,
            open=record.section_kind == 1,
            blend=blend,
            clipped=record.clipped,
        )

    def _settled(self, folder: _Folder) -> tuple[Node, ...]:
        result: list[Node] = []
        has_base = lost_base = False
        for item in reversed(folder.items):
            if not item.clipped:
                has_base, lost_base = isinstance(item, (Layer, Group)), isinstance(item, _Missing)
            elif isinstance(item, (Layer, Group)) and not has_base:
                path = f"{folder.path} / {item.name}" if folder.path else item.name
                if lost_base:
                    item = replace(item, clipped=False, visible=False)
                    reason = "hidden and unclipped, because the layer it clips to was skipped"
                else:
                    item = replace(item, clipped=False)
                    reason = "unclipped, because there is no layer below it"
                self.notes.append(Remark(path, reason))
            if isinstance(item, (Layer, Group)):
                result.append(item)
        return tuple(result)


def _masked(alpha: np.ndarray, mask: tuple[np.ndarray, Rect, int], rect: Rect) -> np.ndarray:
    plane, area, default = mask
    cover = np.full(alpha.shape, default, np.uint8)
    top, bottom = max(area.top, rect.top), min(area.bottom, rect.bottom)
    left, right = max(area.left, rect.left), min(area.right, rect.right)
    if bottom > top and right > left:
        cover[top - rect.top : bottom - rect.top, left - rect.left : right - rect.left] = plane[
            top - area.top : bottom - area.top, left - area.left : right - area.left
        ]
    return ((alpha.astype(np.uint16) * cover + 127) // 255).astype(np.uint8)


def _mask_node(node: Node, mask: tuple[np.ndarray, Rect, int]) -> Node:
    if node.clipped:
        return node
    if isinstance(node, Group):
        return replace(node, children=tuple(_mask_node(child, mask) for child in node.children))
    height, width = node.pixels.shape[:2]
    pixels = node.pixels.copy()
    pixels[..., 3] = _masked(
        pixels[..., 3], mask, Rect(node.y, node.x, node.y + height, node.x + width)
    )
    return replace(node, pixels=pixels)


def _read_resources(cursor: Cursor) -> dict[int, bytes]:
    found: dict[int, bytes] = {}
    while cursor.left >= 12:
        signature = cursor.take(4)
        if signature not in (b"8BIM", b"MeSa", b"AgHg", b"PHUT", b"DCSR"):
            raise PsdError("the image resources are damaged")
        (number,) = cursor.unpack(">H")
        cursor.pascal(2)
        size = cursor.u32()
        data = cursor.take(size)
        cursor.take(min(size % 2, cursor.left))
        found.setdefault(number, data)
    return found


def _dpi(resources: dict[int, bytes]) -> float:
    data = resources.get(1005, b"")
    fixed = int.from_bytes(data[:4], "big") if len(data) >= 4 else 0
    return round(fixed / 65536, 4) if fixed else 72.0


def _find_records(section: Cursor) -> list[Record]:
    if section.left < 4:
        return []
    records = read_records(section.section(section.u32()))
    if records or section.left < 4:
        return records
    section.section(section.u32())
    blocks = read_blocks(section)
    for key in (b"Layr", b"Lr16", b"Lr32"):
        if key in blocks:
            data = memoryview(blocks[key])
            return read_records(Cursor(data, 0, len(data)))
    return []


def _merged(cursor: Cursor, channels: int, height: int, width: int) -> list[_Packed]:
    (method,) = cursor.unpack(">H")
    if method == 0:
        return [_Packed(0, b"", cursor.section(height * width)) for _ in range(channels)]
    if method != 1:
        raise PsdError(f"unknown compression method {method} in the merged picture")
    table = [cursor.take(2 * height) for _ in range(channels)]
    return [
        _Packed(1, counts, cursor.section(int(np.frombuffer(counts, ">u2").sum())))
        for counts in table
    ]


def _background(planes: list[_Packed], height: int, width: int, budget: _Budget) -> Layer:
    budget.spend(height * width * 4)
    pixels = np.full((height, width, 4), 255, np.uint8)
    for channel in range(3):
        pixels[..., channel] = planes[channel].plane(Rect(0, 0, height, width))
    return Layer("Background", pixels)


def read_psd(path: str | os.PathLike[str], max_bytes: int = DEFAULT_MAX_BYTES) -> Document:
    """Read the raster layers of a PSD file.

    Raises PsdError when the file is damaged, is not a PSD, or would need more
    than `max_bytes` of pixel memory.
    """
    with open(path, "rb") as stream:
        if os.fstat(stream.fileno()).st_size >= 1 << 32:
            raise PsdError("the file is too large to be a PSD")
        head = stream.read(26)
        if head[:4] != b"8BPS":
            raise PsdError("this is not a PSD file")
        content = memoryview(head + stream.read())
    cursor = Cursor(content, 4, len(content))
    version, channels, height, width, depth, mode = cursor.unpack(">H6xHIIHH")
    if version == 2:
        raise PsdError("this is a large-document PSB file; save it as PSD to read it")
    if version != 1:
        raise PsdError(f"unknown PSD version {version}")
    if not (1 <= height <= MAX_SIDE and 1 <= width <= MAX_SIDE and 1 <= channels <= 56):
        raise PsdError("the file header has impossible values")
    if depth not in (1, 8, 16, 32) or (mode != 3 and mode not in _MODES):
        raise PsdError("the file header has impossible values")
    unsupported = None
    if depth != 8:
        unsupported = f"{depth}-bit pixels"
    elif mode != 3:
        unsupported = f"{_MODES[mode]} colour"
    elif channels < 3:
        raise PsdError("an RGB file needs at least three channels")

    cursor.section(cursor.u32())
    resources = _read_resources(cursor.section(cursor.u32()))
    records = _find_records(cursor.section(cursor.u32()))
    reader = _LayerReader(unsupported, max_bytes)
    layers = reader.read(records)
    if unsupported:
        if not records:
            reader.skipped.append(Remark("Background", unsupported))
    else:
        planes = _merged(cursor, channels, height, width)
        if not records:
            layers = (_background(planes, height, width, reader.budget),)
    return Document(
        size=(width, height),
        dpi=_dpi(resources),
        layers=layers,
        skipped=tuple(reader.skipped),
        notes=tuple(reader.notes),
        icc=None if unsupported else resources.get(1039),
    )
