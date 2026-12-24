"""What makes a thing usable: it stands on its foot, has its size, is one closed skin, and bends at its bones."""
from __future__ import annotations

import struct
from dataclasses import replace
from typing import Any

import numpy as np

from .glb import Solid, blended, turn_of, turned


def standing(solid: Solid, centimetres: float = 0) -> Solid:
    """Foot on zero, middle above it, the longest side as long as wanted, or as it is."""
    low, high = solid.points.min(0), solid.points.max(0)
    foot = np.array([(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2])
    return _moved(solid, -foot, centimetres / 100 / max(float((high - low).max()), 1e-9) if centimetres else 1.0)


def sized(solid: Solid, centimetres: float) -> Solid:
    """Another size, around the place it stands on."""
    return _moved(solid, np.zeros(3), centimetres / 100 / max(float(solid.size.max()), 1e-9))


def _moved(solid: Solid, by: np.ndarray, times: float) -> Solid:
    points = (solid.points + by) * times
    if not solid.bones:
        return replace(solid, points=points)
    bones = tuple(replace(bone, place=tuple(((np.array(bone.place) + (by if bone.before < 0 else 0)) * times).tolist())) for bone in solid.bones)
    rests = solid.rests.copy()
    rests[:, :3, 3] = (rests[:, :3, 3] - rests[:, :3, :3] @ by) * times
    return replace(solid, points=points, bones=bones, rests=rests)


def places(solid: Solid) -> tuple[np.ndarray, np.ndarray]:
    """One point for each place, and for every point the number of its place."""
    grid = max(float(solid.size.max()), 1e-9) * 1e-6
    _, first, where = np.unique(np.round(solid.points / grid).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    return first, where.reshape(-1)


def welded(solid: Solid) -> tuple[np.ndarray, np.ndarray]:
    """Points and faces with every place there once. The colours cut the skin open along their seams; for a printer it is whole."""
    first, where = places(solid)
    faces = where[solid.faces]
    return solid.points[first], faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]


def openings(faces: np.ndarray) -> int:
    """How many edges have no face on one side. 0 means a printer can tell inside from outside."""
    count = int(faces.max()) + 1 if len(faces) else 0
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    there, times = np.unique(edges[:, 0] * count + edges[:, 1], return_counts=True)
    back, others = np.unique(edges[:, 1] * count + edges[:, 0], return_counts=True)
    same = np.isin(there, back, assume_unique=True)
    unpaired = int(times[~same].sum())
    at = np.searchsorted(back, there[same])
    return unpaired + int(np.maximum(times[same] - others[at], 0).sum())


def pieces(faces: np.ndarray, count: int) -> int:
    """How many parts hang apart in the air."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    used = np.unique(faces)
    links = coo_matrix((np.ones(len(faces) * 2), (np.r_[faces[:, 0], faces[:, 1]], np.r_[faces[:, 1], faces[:, 2]])), (count, count))
    return len(np.unique(connected_components(links, directed=False)[1][used]))


def facts(solid: Solid) -> dict[str, Any]:
    """What one wants to know before it is printed or put into a game."""
    points, faces = welded(solid)
    return {
        "faces": len(solid.faces), "centimetres": centimetres(solid), "closed": openings(faces) == 0, "parts": pieces(faces, len(points)),
        **({"bones": len(solid.bones)} if solid.bones else {"legs": legs(points, faces)}), **({"shown": solid.shown} if solid.shown else {}),
    }


def centimetres(solid: Solid) -> list[float]:
    """Width, height, depth."""
    return [round(float(value) * 100, 1) for value in solid.size]


def legs(points: np.ndarray, faces: np.ndarray) -> int:
    """How many separate things of some size it stands on, cut through a little above the foot and once more higher up. 0 when that is not one number, or when it is not upright."""
    low, size = points.min(0), points.max(0) - points.min(0)
    if size[1] < 1.2 * max(size[0], size[2]):
        return 0
    found = {_cut(points, faces, low[1] + share * size[1], size[1] * 0.03) for share in (0.12, 0.24)}
    return found.pop() if len(found) == 1 else 0


def _cut(points: np.ndarray, faces: np.ndarray, level: float, least: float) -> int:
    above = points[faces, 1] > level
    through = faces[above.any(1) & ~above.all(1)]
    if not len(through):
        return 0
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    links = coo_matrix((np.ones(len(through) * 2), (np.r_[through[:, 0], through[:, 1]], np.r_[through[:, 1], through[:, 2]])), (len(points),) * 2)
    whose = connected_components(links, directed=False)[1]
    used = np.unique(through)
    flat, part = points[used][:, [0, 2]], whose[used]
    return len([one for one in np.unique(part) if np.ptp(flat[part == one], axis=0).max() > least])


def stl(solid: Solid) -> bytes:
    """For a slicer: millimetres, z up, standing on the plate."""
    points, faces = welded(solid)
    corners = ((points * 1000) @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float))[faces].astype("<f4")
    looks = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    looks /= np.maximum(np.linalg.norm(looks, axis=1, keepdims=True), 1e-20)
    rows = np.zeros(len(faces), np.dtype([("look", "<f4", 3), ("corners", "<f4", (3, 3)), ("extra", "<u2")]))
    rows["look"], rows["corners"] = looks, corners
    return b"Underlight, millimetres".ljust(80) + struct.pack("<I", len(faces)) + rows.tobytes()


def with_looks(solid: Solid) -> Solid:
    """A file that does not say where its skin looks gets it from the faces."""
    if solid.looks is not None:
        return solid
    a, b, c = (solid.points[solid.faces[:, n]] for n in range(3))
    flat = np.cross(b - a, c - a)
    looks = np.stack([np.bincount(solid.faces.ravel(), np.repeat(flat[:, axis], 3), len(solid.points)) for axis in range(3)], 1)
    return replace(solid, looks=looks / np.maximum(np.linalg.norm(looks, axis=1, keepdims=True), 1e-20))


def posed(solid: Solid, turns: dict[str, np.ndarray]) -> Solid:
    """The skin after its bones were turned, each by nine numbers in the space of the thing, around its own beginning. It stands on zero again."""
    return _bent(solid, _stands(solid, turns))[0] if solid.bones else solid


def bending(solid: Solid, turns: dict[str, np.ndarray]) -> Solid:
    """The same pose for another program: the skin stays as it was made and the bones stand turned, so that they can go on being moved there."""
    if not solid.bones:
        return solid
    stands = _stands(solid, turns)
    stands = np.array(stands)
    stands[:, 1, 3] -= _bent(solid, stands)[1]
    own = [np.linalg.inv(stands[bone.before]) @ stand if bone.before >= 0 else stand for bone, stand in zip(solid.bones, stands)]
    return replace(solid, bones=tuple(replace(bone, place=tuple(one[:3, 3].tolist()), turn=turn_of(one[:3, :3])) for bone, one in zip(solid.bones, own)))


def _stands(solid: Solid, turns: dict[str, np.ndarray]) -> list[np.ndarray]:
    rest = np.linalg.inv(solid.rests)
    stands = [np.eye(4)] * len(solid.bones)
    for number in downwards(solid):
        bone = solid.bones[number]
        own = np.linalg.inv(rest[bone.before]) @ rest[number] if bone.before >= 0 else rest[number]
        stand = (stands[bone.before] if bone.before >= 0 else np.eye(4)) @ own
        if bone.name in turns:
            around = rest[number][:3, :3]
            stand = stand.copy()
            stand[:3, :3] = stand[:3, :3] @ around.T @ turns[bone.name] @ around
        stands[number] = stand
    return stands


def downwards(solid: Solid) -> list[int]:
    """The numbers of the bones, each after the one it hangs on. A file may name them in any order."""
    order, waiting = [], [number for number, bone in enumerate(solid.bones) if bone.before < 0]
    while waiting:
        number = waiting.pop()
        order.append(number)
        waiting += [other for other, bone in enumerate(solid.bones) if bone.before == number]
    return order


def _bent(solid: Solid, stands: list[np.ndarray] | np.ndarray) -> tuple[Solid, float]:
    bent = blended(solid, np.array(stands) @ solid.rests)
    lowest = float(bent.points[:, 1].min())
    return replace(bent, points=bent.points - (0, lowest, 0)), lowest


__all__ = ["bending", "centimetres", "downwards", "facts", "legs", "openings", "pieces", "places", "posed", "sized", "standing", "stl", "turned", "welded", "with_looks"]
