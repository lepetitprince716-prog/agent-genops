"""Colours after another picture. A model that looks at one often paints in colours it does not have."""
from __future__ import annotations

import numpy as np

from .colour import oklab

_CELL = (0.06, 0.03, 0.03)
_RARE = 0.0015
_WEIGHT = np.array([0.6, 1, 1], np.float32)
_THERE = 0.05
_APART = 0.3
_KEPT_APART = 0.8
_PUSH = 3
_FARTHER = 0.15
_ROUNDS = 12
_LITTLE = 0.04


def matched(colours: np.ndarray, sizes: np.ndarray, like: np.ndarray, stays: np.ndarray) -> np.ndarray:
    """The same colours, with each that the other picture does not have exchanged for one it has. What differed goes on to differ. Skin, the white of eyes and teeth, and what `stays` remain."""
    seen, there = oklab(colours[None])[0] * _WEIGHT, _colours_of(like)
    known = oklab(there[None])[0] * _WEIGHT
    away = np.linalg.norm(seen[:, None] - known, axis=2)
    moves = (away.min(1) > _THERE) & ~_like_skin(seen / _WEIGHT) & ~(_white(seen / _WEIGHT) & (sizes < _LITTLE * sizes.sum())) & ~stays
    if not moves.any():
        return colours
    weight = np.sqrt(sizes / sizes.sum())
    apart = np.minimum(np.linalg.norm(seen[:, None] - seen, axis=2), _APART) * _KEPT_APART
    choice, now = away.argmin(1), seen.copy()
    now[moves] = known[choice[moves]]
    order = np.flatnonzero(moves)[np.argsort(-sizes[moves], kind="stable")]
    for _ in range(_ROUNDS):
        before = choice.copy()
        for one in order:
            lost = np.maximum(apart[one][:, None] - np.linalg.norm(now[:, None] - known, axis=2), 0)
            lost[one] = 0
            cost = away[one] + _PUSH * weight @ lost
            choice[one] = np.where(away[one] < away[one].min() + _FARTHER, cost, np.inf).argmin()
            now[one] = known[choice[one]]
        if (choice == before).all():
            break
    return np.where(moves[:, None], there[choice], colours).astype(np.float32)


def _colours_of(picture: np.ndarray) -> np.ndarray:
    step = max(1, max(picture.shape[:2]) // 400)
    points = picture[::step, ::step, :3].reshape(-1, 3)
    _, cell, count = np.unique(np.floor(oklab(points[None])[0] / _CELL).astype(int), axis=0, return_inverse=True, return_counts=True)
    mean = np.stack([np.bincount(cell.ravel(), points[:, channel]) for channel in range(3)], 1) / count[:, None]
    return mean[count >= min(_RARE * len(points), count.max())].astype(np.float32)


def _like_skin(seen: np.ndarray) -> np.ndarray:
    strength, hue = np.hypot(seen[:, 1], seen[:, 2]), np.degrees(np.arctan2(seen[:, 2], seen[:, 1]))
    return (seen[:, 0] > 0.55) & (strength > 0.025) & (strength < 0.11) & (hue > 20) & (hue < 80)


def _white(seen: np.ndarray) -> np.ndarray:
    return (seen[:, 0] > 0.93) & (np.hypot(seen[:, 1], seen[:, 2]) < 0.03)
