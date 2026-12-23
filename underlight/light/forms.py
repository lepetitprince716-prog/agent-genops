from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter, minimum_filter

from ..keep import smooth, without_strokes

LONGEST = 1536
RULE = 1
"""Raise it whenever `forms` gives something else for the same picture, or the kept ones stay in use."""
_VIEW = 0.9
_JUMP = 0.06
_RIM = 0.009


@dataclass(frozen=True)
class Forms:
    """What a lamp needs to know of a picture, on a grid of at most `LONGEST`.

    `lean` is where the surface looks, to the right and down, as a unit direction without its third part. `height` is how
    far it stands out towards the viewer from the middle of what is near, in widths of the longer side. `near` is 0 where
    the picture lies so far away that a lamp would not reach it. `rim` points out of a thing along its outline and fades inwards.
    """

    lean: np.ndarray
    height: np.ndarray
    near: np.ndarray
    rim: np.ndarray


def forms(picture: np.ndarray, depth: np.ndarray) -> Forms:
    height, width = picture.shape[:2]
    scale = min(1.0, LONGEST / max(height, width))
    size = max(16, round(width * scale)), max(16, round(height * scale))
    guide = without_strokes(_sized(picture, size), 2 * max(1, round(max(size) / 500)) + 1)
    deep = np.log(np.maximum(_sized(depth, size), 1e-3 * float(np.median(depth)) + 1e-6))
    side = max(size)

    reach = 2 * round(side * 0.006) + 1
    low, high = minimum_filter(deep, reach), maximum_filter(deep, reach)
    jump = high - low
    behind = (jump > _JUMP) & (deep > (low + high) / 2)
    torn = np.clip((jump - _JUMP / 2) / _JUMP, 0, 1)

    soft = gaussian_filter(deep, side * 0.0022)
    down, across = np.gradient(soft)
    lean = np.stack([across, down], -1) * _VIEW * side
    lean *= np.minimum(1.0, 1.6 / np.maximum(np.hypot(lean[..., 0], lean[..., 1]), 1e-6))[..., None]
    trust = np.maximum(1 - torn, 0.0)

    lean = smooth(lean.astype(np.float32), (trust + 1e-4).astype(np.float32), _with_depth(guide * 0.4, deep), side * 0.01)
    lean /= np.sqrt(1 + (lean**2).sum(-1, keepdims=True))

    limit = _far_from(deep)
    near = 1 - _step(limit - 0.06, limit + 0.1, deep) if limit is not None else np.ones_like(deep)
    level = np.exp(np.median(deep[near > 0.5]))
    stands = np.clip(_VIEW * (1 - np.exp(deep) / level), -1.6, 0.6)
    told = smooth(np.stack([stands, near], -1).astype(np.float32), np.where(torn > 0.5, 0.02, 1.0).astype(np.float32), _with_depth(guide, deep), side * 0.003)
    return Forms(lean.astype(np.float32), told[..., 0], np.clip((told[..., 1] - 0.03) / 0.94, 0, 1), _rim(behind, jump, side))


def _with_depth(guide: np.ndarray, deep: np.ndarray) -> np.ndarray:
    """Nothing is smoothed across an outline, even where both sides have the same colour."""
    return np.concatenate([guide, (deep * 0.6)[..., None]], -1).astype(np.float32)


def _rim(behind: np.ndarray, jump: np.ndarray, side: int) -> np.ndarray:
    """Only where something stands well before what is behind it. A light from behind would otherwise find every fold."""
    if not behind.any():
        return np.zeros((*behind.shape, 2), np.float32)
    distance, nearest = distance_transform_edt(~behind, return_indices=True)
    down, across = np.gradient(gaussian_filter(distance, side * 0.0035))
    open_ = gaussian_filter(_step(0.12, 0.35, jump[tuple(nearest)]), side * 0.004)
    fades = np.exp(-((distance / (side * _RIM)) ** 2)) * np.clip(distance, 0, 1) * open_
    return (-np.stack([across, down], -1) * fades[..., None]).astype(np.float32)


def _far_from(deep: np.ndarray) -> float | None:
    """The depth behind which the world lies far away: where nearly all of its outline is a jump, and it does not reach the lower edge."""
    small = _sized(deep, (300, max(16, round(300 * deep.shape[0] / deep.shape[1]))))
    jump = maximum_filter(small, 7) - minimum_filter(small, 7)
    best, found = 0.6, None
    for share in np.linspace(0.08, 0.92, 43):
        limit = float(np.quantile(small, share))
        far = small > limit
        if far[-3:].mean() > 0.15:
            continue
        rim = (far[:-1, 1:] != far[:-1, :-1]) | (far[1:, :-1] != far[:-1, :-1])
        torn = float((jump[:-1, :-1][rim] > 0.2).mean()) if rim.any() else 0.0
        if torn > best:
            best, found = torn, limit
    return found


def _step(low: float, high: float, value: np.ndarray) -> np.ndarray:
    share = np.clip((value - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)


def _sized(plane: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    if plane.shape[1::-1] == size:
        return plane.astype(np.float32)
    if plane.ndim == 3:
        return np.stack([_sized(plane[..., n], size) for n in range(plane.shape[2])], -1)
    return np.asarray(Image.fromarray(plane.astype(np.float32)).resize(size, Image.Resampling.BILINEAR))
