from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..hub import Call

Kind = Literal["style", "base"]
FOLDERS: dict[Kind, tuple[str, ...]] = {"style": ("loras",), "base": ("diffusion_models", "checkpoints")}
WEIGHTS = (".safetensors", ".sft", ".gguf", ".ckpt", ".pt", ".pth", ".bin")
PUT_AWAY = "_put_away"
_FACES = tuple(middle + ending for middle in (".preview", "") for ending in (".png", ".webp", ".jpg", ".jpeg"))
_NOTES = (".metadata.json", ".civitai.info", ".json", ".txt")


@dataclass(frozen=True)
class File:
    """One model file. `name` is what ComfyUI's loader calls it, `beside` are the files that belong to it: notes and a picture."""

    id: str
    kind: Kind
    shelf: str
    name: str
    path: Path
    root: Path
    size: int
    stamp: str
    beside: tuple[str, ...] = ()
    link: bool = False

    @property
    def changed(self) -> int:
        """A date before 1970 has a minus of its own."""
        return int(re.match(r"\d+-(-?\d+)", self.stamp)[1])

    @property
    def face(self) -> Path | None:
        return next((self.path.with_name(name) for name in self.beside if name.lower().endswith(_FACES)), None)

    @property
    def notes(self) -> list[Path]:
        return [self.path.with_name(name) for name in self.beside if name.lower().endswith(_NOTES)]


def same(name: str) -> str:
    """One spelling for a name that Windows, Linux and older graphs write in different ways."""
    return name.replace("/", "\\").lower()


def id_of(path: Path | str) -> str:
    return hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8", "replace")).hexdigest()[:10]


def listed(call: Call, kind: Kind) -> list[File]:
    """Every file ComfyUI can load under a name of its own. A folder that is gone is skipped, one that is reached twice is read once."""
    found: list[File] = []
    real: set[str] = set()
    for shelf in FOLDERS[kind]:
        names: set[str] = set()
        for root in call.places.models.get(shelf, ()):
            for file in _files(kind, shelf, root):
                key = os.path.normcase(os.path.realpath(file.path) if file.link else file.path)
                if key in real or file.name.lower() in names:
                    continue
                real.add(key)
                names.add(file.name.lower())
                found.append(file)
    return found


def _files(kind: Kind, shelf: str, root: Path) -> Iterator[File]:
    top = os.path.realpath(root)
    for folder, entries in _folders(top):
        inside = {entry.name.lower(): entry for entry in entries}
        for low, entry in inside.items():
            if not low.endswith(WEIGHTS):
                continue
            stem = low.rsplit(".", 1)[0]
            beside = [inside[stem + ending] for ending in (*_FACES, *_NOTES) if stem + ending in inside]
            try:
                state, dates = entry.stat(), [str(one.stat().st_mtime_ns) for one in beside]
            except OSError:
                continue
            stamp = "-".join([str(state.st_size), str(state.st_mtime_ns), *dates])
            path = os.path.join(folder, entry.name)
            yield File(id_of(path), kind, shelf, os.path.relpath(path, top), Path(path), Path(top), state.st_size, stamp, tuple(b.name for b in beside), entry.is_symlink())


def _folders(top: str) -> Iterator[tuple[str, list[os.DirEntry[str]]]]:
    """Every folder below this one with the files in it. A link that leads nowhere is no file, and neither is a pipe, which would never come to an end."""
    waiting, seen = [top], {os.path.normcase(top)}
    while waiting:
        folder = waiting.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda entry: entry.name.lower())
        except OSError:
            continue
        files = []
        for entry in entries:
            try:
                if not entry.is_dir():
                    if entry.is_file():
                        files.append(entry)
                    continue
            except OSError:
                continue
            real = os.path.normcase(os.path.realpath(entry.path))
            if entry.name.lower() not in (PUT_AWAY, ".git") and real not in seen:
                seen.add(real)
                waiting.append(entry.path)
        yield folder, files


def together(file: File) -> Iterable[Path]:
    """The file and everything that belongs to it."""
    return [file.path, *(file.path.with_name(name) for name in file.beside)]
