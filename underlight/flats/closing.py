"""Bridges between loose stroke ends."""

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

_RING = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))


def _thinning_tables() -> tuple[np.ndarray, np.ndarray]:
    codes = np.arange(256)[:, None] >> np.arange(8) & 1
    north, east, south, west = codes[:, 0], codes[:, 2], codes[:, 4], codes[:, 6]
    count = codes.sum(1)
    rises = ((codes == 0) & (np.roll(codes, -1, 1) == 1)).sum(1)
    loose = (count >= 2) & (count <= 6) & (rises == 1)
    first = loose & (north * east * south == 0) & (east * south * west == 0)
    second = loose & (north * east * west == 0) & (north * south * west == 0)
    return first, second


_TABLES = _thinning_tables()


def _skeleton(ink: np.ndarray, passes: int) -> np.ndarray:
    padded = np.pad(ink, 1)
    width = padded.shape[1]
    flat = padded.ravel()
    offsets = [dy * width + dx for dy, dx in _RING]
    alive = np.flatnonzero(flat)
    for _ in range(passes):
        before = alive.size
        for table in _TABLES:
            code = np.zeros(alive.size, np.uint8)
            for bit, offset in enumerate(offsets):
                code |= flat[alive + offset].astype(np.uint8) << bit
            gone = table[code]
            flat[alive[gone]] = False
            alive = alive[~gone]
        if alive.size == before:
            break
    return padded[1:-1, 1:-1]


def _ends(skeleton: np.ndarray, reach: int) -> tuple[np.ndarray, np.ndarray]:
    padded = np.pad(skeleton, 1)
    points = np.argwhere(padded)
    if not len(points):
        return np.empty((0, 2)), np.empty((0, 2))
    ring = np.array(_RING)
    around = padded[points[:, None, 0] + ring[:, 0], points[:, None, 1] + ring[:, 1]]
    rises = (around & ~np.roll(around, 1, 1)).sum(1)
    tips = points[(rises == 1) & (around.sum(1) <= 2)]
    here = tips.copy()
    for _ in range(reach):
        steps = here[:, None] + ring
        away = ((steps - tips[:, None]) ** 2).sum(2).astype(float)
        away[~padded[steps[..., 0], steps[..., 1]]] = -1
        best = away.argmax(1)
        rows = np.arange(len(tips))
        further = away[rows, best] > ((here - tips) ** 2).sum(1)
        here[further] = steps[rows, best][further]
    heading = (tips - here).astype(float)
    length = np.hypot(heading[:, 0], heading[:, 1])
    firm = length >= min(3.0, reach)
    return tips[firm] - 1.0, heading[firm] / length[firm, None]


def draw_between(target: np.ndarray, starts: np.ndarray, stops: np.ndarray) -> None:
    if not len(starts):
        return
    steps = int(np.ceil(np.abs(stops - starts).max())) + 1
    along = np.linspace(0, 1, steps + 1)[None, :, None]
    points = np.rint(starts[:, None] * (1 - along) + stops[:, None] * along).astype(int)
    # A rounded walk may step diagonally; filling the corner keeps it closed to 4-connected flow.
    target[points[..., 0], points[..., 1]] = True
    target[points[:, 1:, 0], points[:, :-1, 1]] = True


def bridges(ink: np.ndarray, gap: float, size: float) -> np.ndarray:
    """Return the pixels that join loose stroke ends to each other or to the stroke ahead."""
    drawn = np.zeros_like(ink)
    if gap <= 0 or not ink.any():
        return drawn
    tips, heading = _ends(_skeleton(ink, int(8 * size) + 6), int(round(7 * size)) + 3)
    if not len(tips):
        return drawn
    depth = ndimage.distance_transform_edt(ink)
    at = np.rint(tips).astype(int)
    radius = ndimage.maximum_filter(depth, 3)[at[:, 0], at[:, 1]]

    free = np.ones(len(tips), bool)
    pairs = cKDTree(tips).query_pairs(gap + 2 * radius.max(), output_type="ndarray")
    if len(pairs):
        one, two = pairs.T
        across = tips[two] - tips[one]
        length = np.maximum(np.hypot(across[:, 0], across[:, 1]), 1e-6)
        across = across / length[:, None]
        ahead_one = (heading[one] * across).sum(1)
        ahead_two = -(heading[two] * across).sum(1)
        opening = length - radius[one] - radius[two]
        fits = (opening <= gap) & (np.minimum(ahead_one, ahead_two) > 0.5)
        cost = length * (3 - ahead_one - ahead_two)
        chosen = []
        for index in np.flatnonzero(fits)[np.argsort(cost[fits])]:
            if free[one[index]] and free[two[index]]:
                free[one[index]] = free[two[index]] = False
                chosen.append(index)
        draw_between(drawn, tips[one[chosen]], tips[two[chosen]])

    _cast(drawn, ink, tips[free], heading[free], radius[free], gap)
    return drawn


def _cast(
    drawn: np.ndarray,
    ink: np.ndarray,
    tips: np.ndarray,
    heading: np.ndarray,
    radius: np.ndarray,
    gap: float,
) -> None:
    if not len(tips):
        return
    angles = np.deg2rad([0, -12, 12, -24, 24, -36, 36])
    dy = heading[:, :1] * np.cos(angles) + heading[:, 1:] * np.sin(angles)
    dx = heading[:, 1:] * np.cos(angles) - heading[:, :1] * np.sin(angles)
    travel = np.arange(0.0, gap + 2 * radius.max() + 1.5, 0.5)
    y = np.rint(tips[:, 0, None, None] + dy[..., None] * travel).astype(int)
    x = np.rint(tips[:, 1, None, None] + dx[..., None] * travel).astype(int)
    inside = (y >= 0) & (x >= 0) & (y < ink.shape[0]) & (x < ink.shape[1])
    dark = ink[y.clip(0, ink.shape[0] - 1), x.clip(0, ink.shape[1] - 1)] & inside
    left = np.cumsum(~dark, 2) > 0
    hit = dark & left
    first = np.where(hit.any(2), hit.argmax(2), len(travel) - 1)
    opened = (~dark).argmax(2)
    opening = np.where(hit.any(2), travel[first] - travel[opened], np.inf)
    cost = np.where(opening <= gap, opening * (1.6 - 0.6 * np.cos(angles)), np.inf)
    best = cost.argmin(1)
    rows = np.flatnonzero(np.isfinite(cost.min(1)))
    best = best[rows]
    end = np.stack([y[rows, best, first[rows, best]], x[rows, best, first[rows, best]]], 1)
    draw_between(drawn, tips[rows], end.astype(float))
