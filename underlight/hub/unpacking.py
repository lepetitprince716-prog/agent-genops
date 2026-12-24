"""Opens an archive from outside in memory. What a small archive says of its size is no proof, so what really comes out is counted."""
from __future__ import annotations

import io
import tarfile
import zipfile
from pathlib import Path
from typing import IO

LARGEST = 1 << 30
_PIECE = 1 << 20


class TooLarge(Exception):
    """More comes out of it than any program needs."""


def files_in(packed: Path | bytes, most: int = LARGEST) -> dict[str, bytes]:
    """Every file by the name the archive gives it."""
    source = io.BytesIO(packed) if isinstance(packed, bytes) else packed
    found: dict[str, bytes] = {}
    if isinstance(packed, bytes) or zipfile.is_zipfile(packed):
        with zipfile.ZipFile(source) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
            if sum(entry.file_size for entry in entries) > most:
                raise TooLarge
            for entry in entries:
                with archive.open(entry) as file:
                    found[entry.filename] = _read(file, most)
                most -= len(found[entry.filename])
        return found
    with tarfile.open(packed) as archive:
        for entry in archive:
            if entry.isfile() and entry.size > most:
                raise TooLarge
            if entry.isfile() and (file := archive.extractfile(entry)):
                found[entry.name] = _read(file, most)
                most -= len(found[entry.name])
    return found


def _read(file: IO[bytes], most: int) -> bytes:
    body = bytearray()
    while piece := file.read(_PIECE):
        body += piece
        if len(body) > most:
            raise TooLarge
    return bytes(body)
