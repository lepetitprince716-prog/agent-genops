from __future__ import annotations

import os
import secrets
import struct
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import ImageCms

from . import packbits
from .blend import PASS_THROUGH, PSD_KEYS
from .composite import strips
from .model import MAX_SIDE, Group, Layer, Node, checked_nodes, checked_size

MAX_FILE_BYTES = (1 << 31) - 1
MAX_GROUP_LEVELS = 2
_LOCK_ALL = 0x80000007


@lru_cache(maxsize=1)
def _srgb_profile() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _checked_icc(icc: bytes | None) -> bytes:
    if icc is None:
        return _srgb_profile()
    if len(icc) < 128 or icc[36:40] != b"acsp":
        raise ValueError("icc is not an ICC profile")
    if icc[16:20] != b"RGB ":
        raise ValueError("the ICC profile must describe an RGB colour space")
    return bytes(icc)


def _pad(data: bytes, multiple: int) -> bytes:
    return data + bytes(-len(data) % multiple)


def _unicode(text: str) -> bytes:
    encoded = text.encode("utf-16-be")
    return struct.pack(">I", len(encoded) // 2) + encoded


def _pascal(text: bytes, multiple: int) -> bytes:
    return _pad(bytes([len(text)]) + text, multiple)


def _tagged(key: bytes, data: bytes) -> bytes:
    data = _pad(data, 4)
    return b"8BIM" + key + struct.pack(">I", len(data)) + data


def _resource(number: int, data: bytes) -> bytes:
    return b"8BIM" + struct.pack(">HHI", number, 0, len(data)) + _pad(data, 2)


def _rle(counts: np.ndarray, data: bytes) -> bytes:
    return counts.astype(">u2").tobytes() + data


def _trimmed(layer: Layer) -> tuple[np.ndarray, int, int]:
    solid = layer.pixels[..., 3] != 0
    rows, columns = np.flatnonzero(solid.any(axis=1)), np.flatnonzero(solid.any(axis=0))
    if not len(rows):
        return layer.pixels[:0, :0], 0, 0
    top, left = int(rows[0]), int(columns[0])
    place = slice(top, rows[-1] + 1), slice(left, columns[-1] + 1)
    # The file may be given away, and any program can show the colours under a clear place again.
    pixels = layer.pixels[place] * solid[place][..., None]
    if max(pixels.shape[:2]) > MAX_SIDE:
        raise ValueError(f"layer {layer.name!r} is larger than {MAX_SIDE} pixels per side")
    return pixels, layer.x + left, layer.y + top


def _record(
    name: str,
    number: int,
    rect: tuple[int, int, int, int],
    channel_sizes: Sequence[int],
    key: bytes,
    opacity: float,
    clipped: bool,
    flags: int,
    lock: int,
    section: bytes,
) -> bytes:
    # Some programs decode the legacy name with the system code page, so it stays ASCII.
    legacy = name if name.isascii() and name.isprintable() else f"Layer {number}"
    extra = b"".join(
        [
            struct.pack(">I", 0),
            struct.pack(">I", 40) + b"\0\0\xff\xff" * 10,
            _pascal(legacy.encode("ascii")[:31], 4),
            _tagged(b"luni", _unicode(name)),
            _tagged(b"lyid", struct.pack(">I", number)),
            _tagged(b"clbl", b"\1"),
            _tagged(b"infx", b"\0"),
            _tagged(b"knko", b"\0"),
            _tagged(b"lspf", struct.pack(">I", lock)),
            _tagged(b"lclr", bytes(8)),
            section,
        ]
    )
    channels = b"".join(
        struct.pack(">hI", channel, size) for channel, size in zip((-1, 0, 1, 2), channel_sizes)
    )
    return b"".join(
        [
            struct.pack(">4iH", *rect, 4),
            channels,
            b"8BIM" + key,
            struct.pack(">4BI", round(opacity * 255), clipped, flags, 0, len(extra)),
            extra,
        ]
    )


class _LayerSection:
    def __init__(self) -> None:
        self.records: list[bytes] = []
        self.channels: list[bytes] = []

    def add(self, node: Node) -> None:
        if isinstance(node, Group):
            self._marker("</Layer group>", 3, PSD_KEYS["normal"], 1.0, False, True)
            for child in node.children:
                self.add(child)
            key = b"pass" if node.blend == PASS_THROUGH else PSD_KEYS[node.blend]
            self._marker(
                node.name, 1 if node.open else 2, key, node.opacity, node.clipped, node.visible
            )
        else:
            self._raster(node)

    def _marker(
        self, name: str, kind: int, key: bytes, opacity: float, clipped: bool, visible: bool
    ) -> None:
        section = struct.pack(">I", kind) + (b"" if kind == 3 else b"8BIM" + key)
        # The format text calls bit 1 "visible", but programs treat a set bit as hidden.
        self.records.append(
            _record(
                name,
                len(self.records) + 1,
                (0, 0, 0, 0),
                [2] * 4,
                key,
                opacity,
                clipped,
                0x18 | (0 if visible else 2),
                0,
                _tagged(b"lsct", section),
            )
        )
        self.channels.append(bytes(8))

    def _raster(self, layer: Layer) -> None:
        pixels, left, top = _trimmed(layer)
        height, width = pixels.shape[:2]
        if height:
            planes = [
                b"\0\1" + _rle(*packbits.encode(np.ascontiguousarray(pixels[..., channel])))
                for channel in (3, 0, 1, 2)
            ]
        else:
            planes = [b"\0\0"] * 4
        self.records.append(
            _record(
                layer.name,
                len(self.records) + 1,
                (top, left, top + height, left + width),
                [len(plane) for plane in planes],
                PSD_KEYS[layer.blend],
                layer.opacity,
                layer.clipped,
                0x08 | (0 if layer.visible else 2) | (1 if layer.locked else 0),
                _LOCK_ALL if layer.locked else 0,
                b"",
            )
        )
        self.channels.extend(planes)

    def parts(self, transparent: bool) -> list[bytes]:
        if not self.records:
            return [struct.pack(">I", 0)]
        count = len(self.records)
        body = [struct.pack(">h", -count if transparent else count), *self.records, *self.channels]
        body.append(bytes(-sum(map(len, body)) % 4))
        info = sum(map(len, body))
        return [struct.pack(">II", info + 8, info), *body, struct.pack(">I", 0)]


def _merged(nodes: Sequence[Node], size: tuple[int, int]) -> tuple[bool, list[bytes]]:
    counts: list[list[np.ndarray]] = [[], [], [], []]
    data: list[list[bytes]] = [[], [], [], []]
    transparent = False
    for strip in strips(nodes, size):
        alpha = strip[..., 3:]
        # The merged picture is stored over white; readers undo it with the merged alpha.
        strip[..., :3] = strip[..., :3] * alpha + (1 - alpha)
        pixels = np.rint(strip * 255).astype(np.uint8)
        transparent = transparent or bool((pixels[..., 3] != 255).any())
        for channel in range(4):
            row_counts, packed = packbits.encode(np.ascontiguousarray(pixels[..., channel]))
            counts[channel].append(row_counts)
            data[channel].append(packed)
    used = 4 if transparent else 3
    table = np.concatenate([part for channel in counts[:used] for part in channel])
    packed_parts = [part for channel in data[:used] for part in channel]
    return transparent, [b"\0\1", table.astype(">u2").tobytes(), *packed_parts]


def _resources(dpi: float, icc: bytes, transparent: bool) -> bytes:
    fixed = round(dpi * 65536)
    blocks = [_resource(1005, struct.pack(">IHHIHH", fixed, 1, 1, fixed, 1, 1))]
    if transparent:
        blocks += [
            _resource(1006, _pascal(b"Transparency", 1)),
            _resource(1045, _unicode("Transparency\0")),
            _resource(1053, struct.pack(">I", 0)),
        ]
    writer = _unicode("Layered PSD writer")
    blocks += [
        _resource(1039, icc),
        _resource(1057, struct.pack(">IB", 1, 1) + writer + writer + struct.pack(">I", 1)),
    ]
    return b"".join(blocks)


def _check_levels(nodes: Sequence[Node], level: int = 0) -> None:
    for node in nodes:
        if isinstance(node, Group):
            if level == MAX_GROUP_LEVELS:
                raise ValueError(
                    f"group {node.name!r} is nested too deep; "
                    f"at most {MAX_GROUP_LEVELS} group levels are supported"
                )
            _check_levels(node.children, level + 1)


def _replace_file(path: Path, parts: Sequence[bytes]) -> None:
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        with open(temporary, "xb") as stream:
            stream.writelines(parts)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_psd(
    path: str | os.PathLike[str],
    size: tuple[int, int],
    layers: Sequence[Node],
    dpi: float = 300,
    icc: bytes | None = None,
) -> None:
    """Write layers, listed from the bottom up, as an 8-bit RGB PSD of (width, height)."""
    width, height = checked_size(size)
    nodes = checked_nodes(layers)
    _check_levels(nodes)
    if not 1 <= dpi <= 30000:
        raise ValueError(f"dpi must be between 1 and 30000, got {dpi}")
    profile = _checked_icc(icc)

    section = _LayerSection()
    for node in nodes:
        section.add(node)
    transparent, merged = _merged(nodes, (width, height))
    resources = _resources(dpi, profile, transparent)
    header = struct.pack(
        ">4sH6xHIIHH", b"8BPS", 1, 4 if transparent else 3, height, width, 8, 3
    )
    parts = [
        header,
        struct.pack(">II", 0, len(resources)),
        resources,
        *section.parts(transparent),
        *merged,
    ]
    if sum(map(len, parts)) > MAX_FILE_BYTES:
        raise ValueError("the picture needs more than 2 GB, which PSD does not allow")
    _replace_file(Path(path), parts)
