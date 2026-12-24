"""A picture file with its pixels as they are and nothing else in it: no place, no camera, no name, no words."""
from __future__ import annotations

import struct
from collections.abc import Iterator

_PNG = b"\x89PNG\r\n\x1a\n"
_KEPT_PNG = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"iCCP", b"sRGB", b"gAMA", b"cHRM", b"cICP", b"sBIT", b"pHYs"}
_KEPT_WEBP = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ICCP"}
_EXIF_AND_XMP = 0x0C


def bare(body: bytes) -> bytes | None:
    """None when the file is built in a way this does not know."""
    try:
        if body.startswith(_PNG):
            return _PNG + b"".join(_png(body))
        if body.startswith(b"\xff\xd8"):
            return b"\xff\xd8" + b"".join(_jpeg(body))
        if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
            inside = b"WEBP" + b"".join(_webp(body))
            return b"RIFF" + struct.pack("<I", len(inside)) + inside
    except (IndexError, struct.error):
        pass
    return None


def _png(body: bytes) -> Iterator[bytes]:
    at, kind = len(_PNG), b""
    while kind != b"IEND":
        long, kind = struct.unpack_from(">I4s", body, at)
        if kind in _KEPT_PNG:
            yield body[at : at + long + 12]
        at += long + 12


def _jpeg(body: bytes) -> Iterator[bytes]:
    at = 2
    while True:
        if body[at] != 0xFF:
            raise IndexError
        while body[at + 1] == 0xFF:
            at += 1
        mark = body[at + 1]
        if mark == 0xD9:
            yield body[at : at + 2]
            return
        end = at + 2 + struct.unpack_from(">H", body, at + 2)[0]
        inside = body[at + 4 : end]
        if mark == 0xDA:
            while body[end] != 0xFF or body[end + 1] == 0 or 0xD0 <= body[end + 1] <= 0xD7:
                following = body.find(b"\xff", end + 1)
                if following < 0:
                    raise IndexError
                end = following
        # Adobe's own segment says how the colours are written.
        if not (0xE0 <= mark <= 0xEF or mark == 0xFE) or mark == 0xE0 and inside.startswith(b"JFIF\0") or mark == 0xE2 and inside.startswith(b"ICC_PROFILE\0") or mark == 0xEE and inside.startswith(b"Adobe"):
            yield body[at:end]
        at = end


def _webp(body: bytes) -> Iterator[bytes]:
    at, stop = 12, 8 + struct.unpack_from("<I", body, 4)[0]
    while at < min(stop, len(body)):
        kind, long = struct.unpack_from("<4sI", body, at)
        end = at + 8 + long + long % 2
        if kind == b"VP8X":
            yield body[at : at + 8] + bytes([body[at + 8] & ~_EXIF_AND_XMP]) + body[at + 9 : end]
        elif kind in _KEPT_WEBP:
            yield body[at:end]
        at = end
