"""The skin of everything that is no figure, standing on zero. `desk/page/stage/shapes.js` makes the same."""
from __future__ import annotations

import numpy as np

STEP = 0.18
ROUND = 32


def skin(shape: str, size: tuple[float, float, float], window: tuple[float, float, float] | None = None, of: str = "") -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Points, faces, and the direction each point looks. Edges are sharp, so corners are there once for every side."""
    wide, high, deep = size
    if shape == "solid":
        from ..solid import skin_of

        return skin_of(of, size)
    if shape == "ball":
        return _round(wide / 2, [(np.sin(a) * wide / 2, high / 2 - np.cos(a) * high / 2) for a in np.linspace(0, np.pi, ROUND // 2 + 1)], deep / wide, True)
    if shape == "cylinder":
        return _round(wide / 2, [(0, 0), (wide / 2, 0), (wide / 2, 0), (wide / 2, high), (wide / 2, high), (0, high)], deep / wide, False)
    return _boxes(boxes(shape, size, window))


def boxes(shape: str, size: tuple[float, float, float], window: tuple[float, float, float] | None = None) -> list[tuple[float, float, float, float, float, float]]:
    """Middle in x, foot in y, middle in z, and the three sizes."""
    wide, high, deep = size
    if shape == "table":
        top, leg = min(0.05, high / 4), min(0.07, wide / 6, deep / 6)
        x, z = wide / 2 - leg, deep / 2 - leg
        return [(0, high - top, 0, wide, top, deep), *((a * x, 0, b * z, leg, high - top, leg) for a in (-1, 1) for b in (-1, 1))]
    if shape == "stairs":
        count = max(2, round(high / STEP))
        return [(0, 0, deep / 2 - deep * (n + 0.5) / count, wide, high * (n + 1) / count, deep / count) for n in range(count)]
    if shape == "wall" and window:
        open_wide, open_high, sill = min(window[0], wide - 0.1), min(window[1], high - 0.05), min(window[2], high - 0.1)
        over, side = max(high - sill - open_high, 0), (wide - open_wide) / 2
        around = [(-(wide - side) / 2, 0, 0, side, high, deep), ((wide - side) / 2, 0, 0, side, high, deep), (0, 0, 0, open_wide, sill, deep), (0, high - over, 0, open_wide, over, deep)]
        return [box for box in around if box[3] > 0.001 and box[4] > 0.001]
    return [(0, 0, 0, wide, high, deep)]


def top_at(shape: str, size: tuple[float, float, float], x: float, z: float) -> float:
    """How high one stands on it at this place, seen from its own middle."""
    wide, high, deep = size
    if shape == "stairs":
        count = max(2, round(high / STEP))
        return high * (min(max(int((deep / 2 - z) / deep * count), 0), count - 1) + 1) / count
    return high


_CORNERS = np.array([[-1, 0, -1], [1, 0, -1], [1, 0, 1], [-1, 0, 1], [-1, 1, -1], [1, 1, -1], [1, 1, 1], [-1, 1, 1]], float) * (0.5, 1, 0.5)
_SIDES = np.array([[3, 2, 6, 7], [1, 0, 4, 5], [2, 1, 5, 6], [0, 3, 7, 4], [7, 6, 5, 4], [0, 1, 2, 3]])
_LOOKS = np.array([[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]], float)


def _boxes(given: list) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    points = np.concatenate([(_CORNERS[_SIDES] * box[3:] + box[:3]).reshape(-1, 3) for box in given])
    quads = np.arange(len(points)).reshape(-1, 4)
    return points, np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]]), np.tile(np.repeat(_LOOKS, 4, 0), (len(given), 1))


def _round(radius: float, outline: list[tuple[float, float]], flat: float, smooth: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    around = np.arange(ROUND) * 2 * np.pi / ROUND
    points = np.concatenate([np.stack([np.cos(around) * r, np.full(ROUND, y), np.sin(around) * r * flat], 1) for r, y in outline])
    high = outline[-1][1]
    if smooth:
        looks = (points - (0, high / 2, 0)) / np.array([radius, high / 2, radius * flat]) ** 2
    else:
        looks = np.concatenate([np.tile([0, -1.0, 0], (2 * ROUND, 1)), np.tile(np.stack([np.cos(around) * flat, 0 * around, np.sin(around)], 1), (2, 1)), np.tile([0, 1.0, 0], (2 * ROUND, 1))])
    looks = looks / np.linalg.norm(looks, axis=1, keepdims=True)
    ring, step = (grid.ravel() for grid in np.meshgrid(np.arange(len(outline) - 1), np.arange(ROUND), indexing="ij"))
    here, beside = ring * ROUND + step, ring * ROUND + (step + 1) % ROUND
    return points, np.concatenate([np.stack([here, here + ROUND, beside], 1), np.stack([beside, here + ROUND, beside + ROUND], 1)]), looks
