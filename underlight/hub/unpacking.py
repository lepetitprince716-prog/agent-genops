"""Opens an archive from outside in memory. What a small archive says of its size is no proof, so what really comes out is counted, and so is what lies between its files."""
from __future__ import annotations

import importlib
import io
import tarfile
import zipfile
from pathlib import Path
from typing import IO

LARGEST = 1 << 30
MOST_FILES = 100_000
_PIECE = 1 << 20
_BEFORE = 1 << 16
"""A tar tells the name of each file right before it, and some more about it."""
_ABOUT_ALL = 1000
"""What a tar may tell about all files together. Python copies it for each of them."""
_PACKINGS = {b"\x1f\x8b": "gzip", b"BZh": "bz2", b"\xfd7zXZ\0": "lzma"}


class TooLarge(Exception):
    """More comes out of it than any program needs."""


def files_in(packed: Path | bytes, most: int = LARGEST) -> dict[str, bytes]:
    """Every file by the name the archive gives it."""
    if isinstance(packed, bytes) or zipfile.is_zipfile(packed):
        return _in_zip(packed if isinstance(packed, bytes) else packed.read_bytes(), most)
    return _in_tar(packed, most)


def _in_zip(raw: bytes, most: int) -> dict[str, bytes]:
    if raw.count(b"PK\1\2") > MOST_FILES:
        raise TooLarge
    found: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        if sum(entry.file_size for entry in entries) > most or sum(entry.compress_size for entry in entries) > len(raw):
            raise TooLarge
        for entry in entries:
            with archive.open(entry) as file:
                found[entry.filename] = _read(file, most)
            most -= len(found[entry.filename])
    return found


def _in_tar(packed: Path, most: int) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    with _unpacked(packed) as stream, tarfile.open(fileobj=(onwards := _Onwards(stream, most + (MOST_FILES << 10))), mode="r:") as archive:
        for _ in range(MOST_FILES):
            if (entry := archive.next()) is None:
                return found
            archive.members.clear()
            size = entry.size if entry.isfile() else 0
            if not 0 <= size <= most or len(archive.pax_headers) > _ABOUT_ALL:
                raise TooLarge
            onwards.until = onwards.tell() + size + _BEFORE
            if entry.isfile() and (file := archive.extractfile(entry)):
                found[entry.name] = _read(file, most)
                most -= len(found[entry.name])
    raise TooLarge


def _unpacked(packed: Path) -> IO[bytes]:
    with packed.open("rb") as file:
        start = file.read(6)
    packing = next((name for mark, name in _PACKINGS.items() if start.startswith(mark)), "")
    return importlib.import_module(packing).open(packed) if packing else packed.open("rb")


class _Onwards:
    """A tar as it comes out of its packing: read once, never backwards, and never past the place where the next file has to begin."""

    def __init__(self, stream: IO[bytes], most: int) -> None:
        self.stream, self.most, self.until = stream, most, _BEFORE

    def tell(self) -> int:
        return self.stream.tell()

    def seek(self, place: int) -> int:
        self._reaches(place)
        return self.stream.seek(place)

    def read(self, size: int) -> bytes:
        self._reaches(self.tell() + size)
        return self.stream.read(size)

    def _reaches(self, place: int) -> None:
        if not self.tell() <= place <= min(self.until, self.most):
            raise TooLarge


def _read(file: IO[bytes], most: int) -> bytes:
    body = io.BytesIO()
    while piece := file.read(_PIECE):
        body.write(piece)
        if body.tell() > most:
            raise TooLarge
    return body.getvalue()
