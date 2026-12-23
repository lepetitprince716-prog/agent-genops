"""Finds a solid thing by the name of its file and keeps the last few open."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ..hub import Call, Repair, Trouble, places, sheets

if TYPE_CHECKING:
    import numpy as np

    from .glb import Solid


def path_of(of: str) -> Path:
    """`of` is a file below ComfyUI's output folder and nothing else."""
    folder = _output().resolve()
    path = (folder / of).resolve()
    if not path.is_relative_to(folder) or path.suffix.lower() != ".glb" or not path.is_file():
        raise Trouble("solid_gone", file=of[:120])
    return path


def _output() -> Path:
    try:
        return places.inside().output
    except ImportError:
        last = places.last_start()
        return (last.places if last else places.guessed()).output


def kept(of: str) -> Solid:
    path = path_of(of)
    return _read(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=4)
def _read(path: Path, _: int) -> Solid:
    from .form import with_looks
    from .glb import NotRead, read

    try:
        return with_looks(read(path))
    except NotRead as error:
        raise Trouble("solid_not_read", file=path.name, detail=str(error)[:160]) from None


def size_of(of: str) -> tuple[float, float, float]:
    """Its size on a stage. A teacup stands there a metre high, or nobody would find it; next to somebody it can be made as small as it is."""
    size = kept(of).size
    times = max(1.0, 1.0 / float(size.max()))
    return tuple(round(max(float(value) * times, 0.02), 3) for value in size)


def skin_of(of: str, size: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Points, faces and looks in this size, standing on zero with the middle above it."""
    import numpy as np

    solid = kept(of)
    low, own = solid.points.min(0), np.maximum(solid.size, 1e-9)
    times = np.array(size, float) / own
    points = (solid.points - low - own * (0.5, 0, 0.5)) * times
    looks = solid.looks / times
    return points, solid.faces, looks / np.maximum(np.linalg.norm(looks, axis=1, keepdims=True), 1e-12)


def file_of(call: Call, wanted: str) -> str:
    """The file behind `k7dq` or `k7dq/v3`. A file name stays what it is."""
    if wanted.lower().endswith(".glb"):
        return wanted
    sheet, _, version = wanted.partition("/")
    return on(call, sheet, version)[2].file


def on(call: Call, sheet: str = "", version: str = "") -> tuple[sheets.Sheet, sheets.Version, sheets.Piece]:
    """The sheet, its version, and the solid thing on it. Without a version the newest one that has one."""
    paper = sheets.read(call, sheet)
    among = [paper.version(version)] if version else [paper.version(), *reversed(paper.versions)] if paper.now else []
    for one in among:
        piece = next((piece for piece in one.pieces if piece.kind == "model" and piece.file.lower().endswith(".glb")), None)
        if piece and one.state == "done":
            return paper, one, piece
    raise Trouble("no_solid_here", Repair("make", {"card": "make_it_solid", "sheet": paper.id}), sheet=paper.title)
