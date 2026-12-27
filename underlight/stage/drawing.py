"""Draws the skins of a stage without a graphics card: for every point of the picture how far away it is, whose it is and where it looks."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

NEAR = 0.08


@dataclass(frozen=True)
class Seen:
    """`near` is one divided by the distance, 0 where nothing is. `whose` is the number of the skin, -1 for nothing."""

    near: np.ndarray
    whose: np.ndarray
    looks: np.ndarray


def seen(points: np.ndarray, looks: np.ndarray, faces: np.ndarray, whose: np.ndarray, width: int, height: int, zoom: float, flat: bool = False) -> Seen:
    """`points` as the camera sees them: x right, y up, z ahead. `zoom` is how many picture points one metre covers at one metre.
    `flat` looks along z without getting smaller, for the shadows of a far lamp."""
    if not flat:
        points, looks, faces, whose = _cut_near(points, looks, faces, whose)
    ahead = np.ones(len(points)) if flat else points[:, 2]
    over = 1 / np.maximum(ahead, 1e-6)
    x, y = points[:, 0] * over * zoom + width / 2 - 0.5, height / 2 - 0.5 - points[:, 1] * over * zoom
    value = -points[:, 2] if flat else over
    corners = np.stack([x, y, value], 1)[faces]
    near = np.full(width * height, -np.inf if flat else 0.0)
    owner = np.full(width * height, -1, np.int64)
    (ax, ay), (bx, by), (cx, cy) = (corners[:, n, :2].T for n in range(3))
    area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    place, face, value = _filled(corners, area, width, height)
    np.maximum.at(near, place, value)
    front = value == near[place]
    owner[place[front]] = face[front]
    found = owner >= 0
    direction = np.zeros((width * height, 3), np.float32)
    if not flat and found.any():
        face, place = owner[found], np.flatnonzero(found)
        share = _shares(corners[face], area[face], place % width, place // width)
        share = share * over[faces[face]]
        share /= share.sum(1, keepdims=True)
        blended = (looks[faces[face]] * share[..., None]).sum(1)
        direction[found] = blended / np.maximum(np.linalg.norm(blended, axis=1, keepdims=True), 1e-9)
    skins = np.full(len(owner), -1, np.int64)
    skins[found] = whose[owner[found]]
    return Seen(near.reshape(height, width), skins.reshape(height, width), direction.reshape(height, width, 3))


def _filled(corners: np.ndarray, area: np.ndarray, width: int, height: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Row by row: every picture point inside every face, and the value of the face there."""
    first = np.maximum(np.ceil(corners[..., 1].min(1)), 0).astype(np.int64)
    rows = np.minimum(np.floor(corners[..., 1].max(1)), height - 1).astype(np.int64) - first + 1
    faces = np.repeat(np.arange(len(corners)), np.where(np.abs(area) > 1e-9, np.maximum(rows, 0), 0))
    y = first[faces] + _counted(faces)
    left, right = np.full(len(faces), np.inf), np.full(len(faces), -np.inf)
    for one, two in ((0, 1), (1, 2), (2, 0)):
        from_x, from_y = corners[faces, one, 0], corners[faces, one, 1]
        long = corners[faces, two, 1] - from_y
        with np.errstate(divide="ignore", invalid="ignore"):
            share = (y - from_y) / long
            x = from_x + share * (corners[faces, two, 0] - from_x)
        crosses = (share >= 0) & (share <= 1)
        left, right = np.where(crosses, np.minimum(left, x), left), np.where(crosses, np.maximum(right, x), right)
    start = np.ceil(np.clip(left, 0, width)).astype(np.int64)
    count = np.maximum(np.floor(np.clip(right, -1, width - 1)).astype(np.int64) - start + 1, 0)
    span = np.repeat(np.arange(len(faces)), count)
    x, y, face = start[span] + _counted(span), y[span], faces[span]
    a, b, c = (corners[:, n] for n in range(3))
    with np.errstate(divide="ignore", invalid="ignore"):
        across = ((b[:, 2] - a[:, 2]) * (c[:, 1] - a[:, 1]) - (c[:, 2] - a[:, 2]) * (b[:, 1] - a[:, 1])) / area
        down = ((c[:, 2] - a[:, 2]) * (b[:, 0] - a[:, 0]) - (b[:, 2] - a[:, 2]) * (c[:, 0] - a[:, 0])) / area
    return y * width + x, face, a[face, 2] + across[face] * (x - a[face, 0]) + down[face] * (y - a[face, 1])


def _counted(same: np.ndarray) -> np.ndarray:
    """0, 1, 2 within every run of one number."""
    if not len(same):
        return same
    begins = np.flatnonzero(np.r_[True, same[1:] != same[:-1]])
    return np.arange(len(same)) - np.repeat(begins, np.diff(np.r_[begins, len(same)]))


def _shares(corner: np.ndarray, area: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    a = ((corner[:, 1, 0] - x) * (corner[:, 2, 1] - y) - (corner[:, 1, 1] - y) * (corner[:, 2, 0] - x)) / area
    b = ((corner[:, 2, 0] - x) * (corner[:, 0, 1] - y) - (corner[:, 2, 1] - y) * (corner[:, 0, 0] - x)) / area
    return np.stack([a, b, 1 - a - b], 1)


def _cut_near(points: np.ndarray, looks: np.ndarray, faces: np.ndarray, whose: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """What reaches behind the camera is cut off in front of it."""
    ahead = points[faces, 2] > NEAR
    whole = ahead.all(1)
    more_points, more_looks, more_faces, more_whose = [points], [looks], [faces[whole]], [whose[whole]]
    count = len(points)
    for face in np.flatnonzero(ahead.any(1) & ~whole):
        kept = []
        for one, two in ((0, 1), (1, 2), (2, 0)):
            p, q = faces[face, one], faces[face, two]
            if points[p, 2] > NEAR:
                kept.append((points[p], looks[p]))
            if (points[p, 2] > NEAR) != (points[q, 2] > NEAR):
                share = (NEAR - points[p, 2]) / (points[q, 2] - points[p, 2])
                kept.append((points[p] + (points[q] - points[p]) * share, looks[p] + (looks[q] - looks[p]) * share))
        more_points.append(np.array([point for point, _ in kept]))
        more_looks.append(np.array([look for _, look in kept]))
        more_faces.append(np.array([[count, count + n, count + n + 1] for n in range(1, len(kept) - 1)]))
        more_whose.append(np.full(len(kept) - 2, whose[face]))
        count += len(kept)
    return np.concatenate(more_points), np.concatenate(more_looks), np.concatenate(more_faces), np.concatenate(more_whose)


def smooth(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Where every point of a rounded skin looks: the middle of the faces around it."""
    a, b, c = (points[faces[:, n]] for n in range(3))
    normal = np.cross(b - a, c - a)
    looks = np.zeros_like(points)
    for n in range(3):
        np.add.at(looks, faces[:, n], normal)
    return looks / np.maximum(np.linalg.norm(looks, axis=1, keepdims=True), 1e-12)
