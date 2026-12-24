from __future__ import annotations

import ctypes
import os
import struct
from pathlib import Path


def _ansi(data: bytes, start: int) -> str:
    raw = data[start : data.index(b"\0", start)]
    own = (f"cp{ctypes.windll.kernel32.GetACP()}",) if os.name == "nt" else ()
    for encoding in (*own, "utf-8", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _wide(data: bytes, start: int) -> str:
    end = start
    while data[end : end + 2] not in (b"\0\0", b""):
        end += 2
    return data[start:end].decode("utf-16-le", "replace")


def targets(data: bytes) -> list[str]:
    """Target and working folder of a .lnk file ([MS-SHLLINK])."""
    found: list[str] = []
    if len(data) < 76 or data[:4] != b"L\0\0\0":
        return found
    try:
        flags = struct.unpack_from("<I", data, 20)[0]
        at = 76
        if flags & 0x01:
            at += 2 + struct.unpack_from("<H", data, at)[0]
        if flags & 0x02:
            size, header, info = struct.unpack_from("<III", data, at)
            if info & 0x01:
                if header >= 0x24:
                    found.append(_wide(data, at + struct.unpack_from("<I", data, at + 28)[0]))
                else:
                    found.append(_ansi(data, at + struct.unpack_from("<I", data, at + 16)[0]))
            at += size
        width = 2 if flags & 0x80 else 1
        for bit in (0x04, 0x08, 0x10):
            if not flags & bit:
                continue
            count = struct.unpack_from("<H", data, at)[0]
            raw = data[at + 2 : at + 2 + count * width]
            at += 2 + count * width
            if bit == 0x10:
                found.append(raw.decode("utf-16-le" if width == 2 else "gbk", "replace"))
    except (struct.error, ValueError):
        pass
    return [t for t in found if t]


def read(path: Path) -> list[str]:
    try:
        with path.open("rb") as handle:
            return targets(handle.read(65536))
    except OSError:
        return []
