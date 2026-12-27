"""Finds a solid thing by the name of its file and keeps the last few open."""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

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
        raise Trouble("solid_not_read", file=path.name, detail={"text": error.why} if error.why else str(error)[:160]) from None


def size_of(of: str) -> tuple[float, float, float]:
    """Its size on a stage. A teacup stands there a metre high, or nobody would find it; next to somebody it can be made as small as it is."""
    size = kept(of).size
    times = max(1.0, 1.0 / float(size.max()))
    return tuple(round(max(float(value) * times, 0.02), 3) for value in size)


def pose_of(of: str) -> tuple[str, str]:
    """The thing as it was made, and the pose this file is frozen in, or nothing."""
    frozen = _FROZEN.fullmatch(of)
    return (frozen[1] + ".glb", frozen[2]) if frozen else (of, "")


_FROZEN = re.compile(r"(.+)\.([a-z_]+)-[0-9a-f]{4}\.glb")


def in_pose(of: str, pose: str, name: str = "", sheet: str = "") -> str:
    """The file of the thing frozen in a pose, kept beside its own. `straight` is as it was made. `name` and `sheet` are for the words when it cannot."""
    made, now = pose_of(of)
    pose = str(pose or "").strip().replace(" ", "_").replace("-", "_").lower()
    if pose == now:
        return of
    if pose in ("", "straight"):
        return made
    from .bones import marked, poses, turns
    from .form import posed
    from .glb import write

    solid = kept(made)
    can = poses(solid)
    if not can:
        raise Trouble("no_joints_here", *([Repair("make", {"card": "give_it_bones", "sheet": sheet.partition("/")[0]})] if sheet else []), name=name or Path(made).stem)
    if pose not in can:
        raise Trouble("not_a_choice", argument="pose", given=pose[:40], choices=", ".join(["straight", *can]))
    file = f"{made.removesuffix('.glb')}.{pose}-{marked(solid, pose)}.glb"
    target = path_of(made).with_name(Path(file).name)
    if not target.is_file():
        write(replace(posed(solid, turns(can[pose])), bones=(), held=None, held_by=None, rests=None), target, pose)
    return file


def stands(of: str, given: dict[str, Any], before: tuple[str, tuple[float, float, float]] | None = None) -> tuple[str, tuple[float, float, float]]:
    """The file and the size of a thing on a stage. `given` may hold a `pose`, and a `size` of one number: how long its longest side is as it was made.
    `before` is how it stood there: in another pose it stays as large as it was."""
    made, now = pose_of(of)
    same = before is not None and pose_of(before[0])[0] == made
    if "pose" in given:
        file = in_pose(before[0] if same and not now else of, given["pose"], str(given.get("name", "")))
    else:
        file = before[0] if same and not now else of
    like, size = before if same else (made, size_of(made)) if "pose" in given else (file, size_of(file))
    if file != like:
        times = size[1] / max(float(kept(like).size[1]), 1e-9)
        size = tuple(round(max(float(value) * times, 0.02), 3) for value in kept(file).size)
    longest = given.get("size")
    if isinstance(longest, (int, float)):
        rest = max(size) if file == made else size[1] / max(float(kept(file).size[1]), 1e-9) * float(kept(made).size.max())
        size = tuple(round(value * longest / rest, 3) for value in size)
    return file, size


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
