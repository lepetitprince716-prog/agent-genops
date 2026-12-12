# SPDX-License-Identifier: Apache-2.0
"""PNG with the standard library: metadata text chunks, grayscale and RGB decoding, RGB writing and crops."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PNGError(Exception):
    """The file is not a PNG this module can read."""


def _chunks(data: bytes):
    if not data.startswith(SIGNATURE):
        raise PNGError("not a PNG file")
    pos = len(SIGNATURE)
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        yield kind, body
        pos += 12 + length
        if kind == b"IEND":
            break


def read_text_chunks(path: Path) -> dict[str, str]:
    """Return tEXt/zTXt/iTXt chunks; ComfyUI stores the API graph under 'prompt'."""
    out: dict[str, str] = {}
    for kind, body in _chunks(path.read_bytes()):
        try:
            if kind == b"tEXt":
                key, _, text = body.partition(b"\x00")
                out[key.decode("latin-1")] = text.decode("latin-1")
            elif kind == b"zTXt":
                key, _, rest = body.partition(b"\x00")
                out[key.decode("latin-1")] = zlib.decompress(rest[1:]).decode("latin-1")
            elif kind == b"iTXt":
                key, _, rest = body.partition(b"\x00")
                compressed, rest = rest[0], rest[2:]
                _lang, _, rest = rest.partition(b"\x00")
                _translated, _, text = rest.partition(b"\x00")
                if compressed:
                    text = zlib.decompress(text)
                out[key.decode("latin-1")] = text.decode("utf-8")
        except (zlib.error, UnicodeDecodeError, IndexError):
            continue
    return out


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _decode(path: Path) -> tuple[int, int, int, int, list[bytearray]]:
    """Unfiltered rows of a non-interlaced 8- or 16-bit PNG: width, height, channels, bit depth, rows."""
    width = height = depth = color = None
    idat = bytearray()
    for kind, body in _chunks(path.read_bytes()):
        if kind == b"IHDR":
            if len(body) != 13:
                raise PNGError("damaged PNG: the header is cut short")
            width, height, depth, color, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
            if not width or not height:
                raise PNGError("damaged PNG: the image has no pixels")
            if interlace:
                raise PNGError("interlaced PNG is not supported")
        elif kind == b"IDAT":
            idat.extend(body)
    if width is None:
        raise PNGError("missing IHDR")
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
    if channels is None or depth not in (8, 16):
        raise PNGError(f"unsupported PNG (color type {color}, bit depth {depth})")
    bpp = channels * depth // 8
    stride = width * bpp
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise PNGError(f"damaged PNG: {exc}") from None
    if len(raw) < height * (stride + 1):
        raise PNGError("damaged PNG: the image data is cut short")
    prev = bytearray(stride)
    rows: list[bytearray] = []
    pos = 0
    for _ in range(height):
        ftype = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                up_left = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], up_left)) & 0xFF
        elif ftype != 0:
            raise PNGError(f"bad filter type {ftype}")
        prev = line
        rows.append(line)
    return width, height, channels, depth, rows


def decode_rgb(path: Path) -> tuple[int, int, list[bytes]]:
    """Decode to 8-bit RGB rows (alpha dropped, gray expanded, 16-bit cut to its high byte)."""
    width, height, channels, depth, rows = _decode(path)
    out: list[bytes] = []
    for line in rows:
        if depth == 16:
            line = line[0::2]
        rgb = bytearray(width * 3)
        if channels >= 3:
            for c in range(3):
                rgb[c::3] = line[c::channels]
        else:
            for c in range(3):
                rgb[c::3] = line[0::channels]
        out.append(bytes(rgb))
    return width, height, out


def write_rgb(path: Path, width: int, height: int, rows: list[bytes]) -> None:
    """Write 8-bit RGB rows as a PNG."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = zlib.compress(b"".join(b"\x00" + row for row in rows), 6)
    path.write_bytes(SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", data) + chunk(b"IEND", b""))


def crop_rgb(rows: list[bytes], box: tuple[int, int, int, int]) -> list[bytes]:
    x0, y0, x1, y1 = box
    return [row[x0 * 3:x1 * 3] for row in rows[y0:y1]]


def decode_gray(path: Path) -> tuple[int, int, list[bytearray]]:
    """Decode a non-interlaced 8- or 16-bit PNG to 8-bit grayscale rows."""
    width, height, channels, depth, rows = _decode(path)
    step = depth // 8
    bpp = channels * step
    out: list[bytearray] = []
    for line in rows:
        gray = bytearray(width)
        for x in range(width):
            base = x * bpp
            if channels >= 3:
                r, g, b = line[base], line[base + step], line[base + 2 * step]
                gray[x] = (r * 299 + g * 587 + b * 114) // 1000
            else:
                gray[x] = line[base]
        out.append(gray)
    return width, height, out


def sharpness(path: Path, max_side: int = 512) -> float:
    """Variance of a 4-neighbour Laplacian on a subsampled grayscale image (higher = sharper)."""
    width, height, rows = decode_gray(path)
    step = max(1, max(width, height) // max_side)
    sub = [row[::step] for row in rows[::step]]
    h, w = len(sub), len(sub[0]) if sub else 0
    if h < 3 or w < 3:
        return 0.0
    total = total_sq = 0.0
    count = 0
    for y in range(1, h - 1):
        above, row, below = sub[y - 1], sub[y], sub[y + 1]
        for x in range(1, w - 1):
            lap = above[x] + below[x] + row[x - 1] + row[x + 1] - 4 * row[x]
            total += lap
            total_sq += lap * lap
            count += 1
    mean = total / count
    return total_sq / count - mean * mean


def dimensions(path: Path) -> tuple[int, int] | None:
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or not head.startswith(SIGNATURE) or head[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", head[16:24])
    return (width, height) if width and height else None


def _pixel_data_size(path: Path) -> int:
    return sum(len(body) for kind, body in _chunks(path.read_bytes()) if kind == b"IDAT")


def flat_color(path: Path) -> dict[str, float] | None:
    """Brightness stats when the image is one flat color (black output), else None.

    Flat pixel data compresses to a few bytes per thousand pixels, so a large image whose pixel data takes
    more than 0.02 bytes per pixel is passed without decoding it. Text chunks do not count: ComfyUI writes
    the whole workflow into the file."""
    size = dimensions(path)
    if size is None:
        return None
    pixels = size[0] * size[1]
    if pixels > 512 * 512 and _pixel_data_size(path) / pixels > 0.02:
        return None
    found = stats(path)
    return found if found["std"] < 2.0 else None


def stats(path: Path) -> dict[str, float]:
    """Mean brightness and the largest spread of the red, green and blue values; a near-zero spread means
    one flat color (a black or blank image). Colors of equal brightness still count as different."""
    width, height, rows = decode_rgb(path)
    step = max(1, max(width, height) // 256)
    channels = [[v for row in rows[::step] for v in row[c::3][::step]] for c in range(3)]
    n = len(channels[0])
    means = [sum(values) / n for values in channels]
    spread = max((sum((v - m) ** 2 for v in values) / n) ** 0.5 for values, m in zip(channels, means))
    mean = (means[0] * 299 + means[1] * 587 + means[2] * 114) / 1000
    return {"width": width, "height": height, "mean": mean, "std": spread}
