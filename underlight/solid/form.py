"""What makes a thing usable: it stands on its foot, has its size, is one closed skin, and bends at its bones."""
from __future__ import annotations

import struct
from dataclasses import replace
from typing import Any

import numpy as np

from .glb import Solid, turned


def standing(solid: Solid, centimetres: float) -> Solid:
    """Foot on zero, middle above it, the longest side as long as wanted."""
    low, high = solid.points.min(0), solid.points.max(0)
    foot = np.array([(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2])
    return _moved(solid, -foot, centimetres / 100 / max(float((high - low).max()), 1e-9))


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


def welded(solid: Solid) -> tuple[np.ndarray, np.ndarray]:
    """Points and faces with every place there once. The colours cut the skin open along their seams; for a printer it is whole."""
    grid = max(float(solid.size.max()), 1e-9) * 1e-6
    _, first, where = np.unique(np.round(solid.points / grid).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    faces = where.reshape(-1)[solid.faces]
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
    return {"faces": len(solid.faces), "centimetres": [round(float(value) * 100, 1) for value in solid.size], "closed": openings(faces) == 0, "parts": pieces(faces, len(points)), **({"bones": len(solid.bones)} if solid.bones else {})}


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
    if not solid.bones:
        return solid
    rest = np.linalg.inv(solid.rests)
    stands: list[np.ndarray] = []
    for number, bone in enumerate(solid.bones):
        own = np.linalg.inv(rest[bone.before]) @ rest[number] if bone.before >= 0 else rest[number]
        stand = (stands[bone.before] if bone.before >= 0 else np.eye(4)) @ own
        if bone.name in turns:
            around = rest[number][:3, :3]
            stand = stand.copy()
            stand[:3, :3] = stand[:3, :3] @ around.T @ turns[bone.name] @ around
        stands.append(stand)
    moves = np.array(stands) @ solid.rests
    share = solid.held / np.maximum(solid.held.sum(1, keepdims=True), 1e-9)
    blended = (moves[solid.held_by] * share[..., None, None]).sum(1)
    points = np.einsum("nij,nj->ni", blended[:, :3, :3], solid.points) + blended[:, :3, 3]
    points[:, 1] -= points[:, 1].min()
    looks = None if solid.looks is None else np.einsum("nij,nj->ni", blended[:, :3, :3], solid.looks)
    return replace(solid, points=points, looks=looks if looks is None else looks / np.maximum(np.linalg.norm(looks, axis=1, keepdims=True), 1e-12))


__all__ = ["facts", "openings", "pieces", "posed", "sized", "standing", "stl", "turned", "welded", "with_looks"]
