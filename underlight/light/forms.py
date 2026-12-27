from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter, minimum_filter, uniform_filter

from ..keep import smooth, without_strokes

LONGEST = 1536
RULE = 11
"""Raise it whenever `forms` gives something else for the same picture, or the kept ones stay in use."""
_VIEW = 0.9
_JUMP = 0.025
_RIM = 0.012
_SKY = 0.6
"""As sure as this is sure enough: where there is no sky the model says nearly 0."""


@dataclass(frozen=True)
class Forms:
    """What a lamp needs to know of a picture, on a grid of at most `LONGEST`.

    `lean` is where the surface looks, to the right and down, as a unit direction without its third part. `height` is how
    far it stands out towards the viewer from the middle of what is near, in widths of the longer side. `near` is 0 where
    the picture lies so far away that a lamp would not reach it; there the other planes only carry on what stands before it. `rim` points out of a thing along its outline and fades inwards.
    """

    lean: np.ndarray
    height: np.ndarray
    near: np.ndarray
    rim: np.ndarray


def forms(picture: np.ndarray, depth: np.ndarray, sky: np.ndarray | None = None) -> Forms:
    height, width = picture.shape[:2]
    scale = min(1.0, LONGEST / max(height, width))
    size = max(16, round(width * scale)), max(16, round(height * scale))
    seen = _sized(picture, size)
    guide = without_strokes(seen, 2 * max(1, round(max(size) / 500)) + 1)
    deep = np.log(np.maximum(_sized(depth, size), 1e-3 * float(np.median(depth)) + 1e-6))
    side = max(size)
    open_ = None if sky is None else _one_answer(np.clip(_sized(sky, size) / _SKY, 0, 1), _with_depth(guide, deep, 0.05), side)
    if open_ is not None and not 0.02 < (open_ > 0.5).mean() < 0.98:
        open_ = None
    if open_ is not None:
        ground = open_ < 0.5
        deep = np.where(ground, deep, np.quantile(deep[ground], 0.99) + 0.4).astype(np.float32)
    deep = _to_the_outline(deep, guide, side)

    jump, middle = _jumps(deep, 2 * round(side * 0.006) + 1)
    torn = np.clip((jump - _JUMP / 2) / _JUMP, 0, 1)

    soft = gaussian_filter(deep, side * 0.0022)
    down, across = np.gradient(soft)
    lean = np.stack([across, down], -1) * _VIEW * side
    lean *= np.minimum(1.0, 1.6 / np.maximum(np.hypot(lean[..., 0], lean[..., 1]), 1e-6))[..., None]
    trust = np.maximum(1 - torn, 0.0) * _off_the_shoulder(deep, jump, middle, side)

    lean = smooth(lean.astype(np.float32), (trust + 1e-4).astype(np.float32), _with_depth(guide * 0.4, deep, 4.0), side * 0.01)
    lean /= np.sqrt(1 + (lean**2).sum(-1, keepdims=True))

    limit = _far_from(deep)
    near = 1 - _step(limit - 0.08, limit + 0.08, deep) if limit is not None else np.ones_like(deep)
    if open_ is not None:
        near = near * (1 - open_) * _in_reach(deep, ground)
    if limit is not None or open_ is not None:
        near = _one_answer(near, _with_depth(guide, deep), side)
        if not _seen_as_an_edge(near < 0.5, guide, deep):
            near = np.ones_like(near)
    level = np.exp(np.median(deep[near > 0.5] if (near > 0.5).any() else deep))
    stands = np.clip(_VIEW * (1 - np.exp(deep) / level), -1.6, 0.6)
    told = smooth(np.stack([stands, near], -1).astype(np.float32), np.where(torn > 0.5, 0.02, 1.0).astype(np.float32), _with_depth(guide, deep), side * 0.003)
    told[..., 1] = np.clip((told[..., 1] - 0.03) / 0.94, 0, 1)

    drawn = _Outline(seen, side)
    border = _seam(jump > _JUMP / 2, side)
    surface = drawn.follow(_carried_on(np.dstack([lean, told[..., 0]]), told[..., 1] > 0.5, side), border)
    near = np.clip(drawn.follow(told[..., 1:], _seam(_uneven(told[..., 1]), side))[..., 0], 0, 1)
    return Forms(surface[..., :2], surface[..., 2], near, _rim(deep, jump, middle, drawn, side))


def _off_the_shoulder(deep: np.ndarray, jump: np.ndarray, middle: np.ndarray, side: int) -> np.ndarray:
    """Beside a thing the model lets the wall behind it swell towards it. Lit, that swelling is a glow around the thing."""
    cliff = jump > 0.12
    if not cliff.any():
        return np.ones_like(deep)
    distance, nearest = distance_transform_edt(~cliff, return_indices=True)
    behind = deep > middle[tuple(nearest)]
    return np.where(behind, _step(side * 0.008, side * 0.028, distance), 1.0)


def _carried_on(surface: np.ndarray, near: np.ndarray, side: int) -> np.ndarray:
    """Beyond the outline before the far distance the surface goes on as it was. A hair that is half sky would otherwise stand half way to the sky, behind the lamp."""
    near = minimum_filter(near, 2 * max(1, round(side * 0.0035)) + 1)  # the last points before the outline already lean into the sky
    if near.all() or not near.any():
        return surface.astype(np.float32)
    nearest = tuple(distance_transform_edt(~near, return_distances=False, return_indices=True))
    beyond = gaussian_filter(surface[nearest], (side * 0.002, side * 0.002, 0))
    return np.where(near[..., None], surface, beyond).astype(np.float32)


class _Outline:
    """Puts what changes at an outline exactly on the outline that is drawn: half pixels and single hairs get their share.
    After He, Sun and Tang 2013, guided image filtering."""

    def __init__(self, seen: np.ndarray, side: int) -> None:
        self.seen, self.width = seen, 2 * max(2, round(side * 0.0045)) + 1
        self.middle = self._around(seen)
        spread = np.stack([self._around(seen * seen[..., n : n + 1]) - self.middle * self.middle[..., n : n + 1] for n in range(3)], -1)
        self.inverse = np.linalg.inv(spread + np.eye(3, dtype=np.float32) * 2e-4).astype(np.float32)

    def _around(self, plane: np.ndarray) -> np.ndarray:
        return uniform_filter(plane, (self.width, self.width, *[1] * (plane.ndim - 2)))

    def follow(self, plane: np.ndarray, where: np.ndarray) -> np.ndarray:
        middle, result = self._around(plane), np.empty_like(plane)
        for n in range(plane.shape[2]):
            along = self._around(self.seen * plane[..., n : n + 1]) - self.middle * middle[..., n : n + 1]
            slope = np.einsum("...ij,...j->...i", self.inverse, along)
            start = middle[..., n] - (slope * self.middle).sum(-1)
            result[..., n] = (self._around(slope) * self.seen).sum(-1) + self._around(start[..., None])[..., 0]
        return plane + (result - plane) * where[..., None]


def _seam(there: np.ndarray, side: int) -> np.ndarray:
    wide = maximum_filter(there.astype(np.float32), 2 * max(2, round(side * 0.005)) + 1)
    return np.clip(gaussian_filter(wide, side * 0.0015) * 1.02, 0, 1)


def _uneven(plane: np.ndarray) -> np.ndarray:
    return maximum_filter(plane, 3) - minimum_filter(plane, 3) > 0.1


def _one_answer(share: np.ndarray, guide: np.ndarray, side: int) -> np.ndarray:
    """What looks like one area gets one answer. The model wavers inside water and evening skies, and its doubt would be seen as stains."""
    return _step(0.3, 0.7, smooth(share[..., None].astype(np.float32), np.ones_like(share, np.float32), guide, side * 0.05)[..., 0])


def _seen_as_an_edge(far: np.ndarray, guide: np.ndarray, deep: np.ndarray) -> bool:
    """Where the far begins, something is drawn or the depth breaks. A line across blank paper is the model's doubt, and light would stop there for no reason."""
    size = 600, max(16, round(600 * far.shape[0] / far.shape[1]))
    far, guide, deep = _sized(far, size) > 0.5, _sized(guide, size), _sized(deep, size)
    border = np.zeros_like(far)
    border[:-1, :-1] = (far[:-1, 1:] != far[:-1, :-1]) | (far[1:, :-1] != far[:-1, :-1])
    if not border.any():
        return True
    drawn = (maximum_filter(guide, (7, 7, 1)) - minimum_filter(guide, (7, 7, 1))).max(-1) > 0.08
    broken = maximum_filter(deep, 9) - minimum_filter(deep, 9) > 0.15
    return bool((drawn | broken)[border].mean() > 0.88)


def _in_reach(deep: np.ndarray, ground: np.ndarray) -> np.ndarray:
    """Out of doors no wall stops the light, and it ends some way behind what is nearest. In a room the back wall may be as far."""
    nearest = float(np.quantile(deep[ground], 0.25))
    return 1 - _step(nearest + 0.45, nearest + 0.95, deep)


def _to_the_outline(deep: np.ndarray, guide: np.ndarray, side: int) -> np.ndarray:
    """Depth is felt on a coarse grid. Around a jump it is taken from further away on both sides, up to the edge that is drawn."""
    torn = _jumps(deep, 2 * round(side * 0.004) + 1)[0] > _JUMP
    if not torn.any():
        return deep
    drawn = smooth(deep[..., None], np.where(torn, 1e-4, 1.0).astype(np.float32), _with_depth(guide, deep, 0.25), side * 0.01)[..., 0]
    share = np.clip(gaussian_filter(torn.astype(np.float32), side * 0.0012) * 2, 0, 1)
    return deep + (drawn - deep) * share


def _jumps(deep: np.ndarray, reach: int) -> tuple[np.ndarray, np.ndarray]:
    """How far depth falls at a place, and the depth half way down. A steep floor falls three times as far over three times the way; a cliff does not."""
    low, high = minimum_filter(deep, reach), maximum_filter(deep, reach)
    wide = maximum_filter(deep, 3 * reach) - minimum_filter(deep, 3 * reach)
    return (high - low) * _step(0.4, 0.65, (high - low) / np.maximum(wide, 1e-6)), (low + high) / 2


def _with_depth(guide: np.ndarray, deep: np.ndarray, weight: float = 0.6) -> np.ndarray:
    """Nothing is smoothed across an outline, even where both sides have the same colour."""
    return np.concatenate([guide, (deep * weight)[..., None]], -1).astype(np.float32)


def _rim(deep: np.ndarray, jump: np.ndarray, middle: np.ndarray, drawn: _Outline, side: int) -> np.ndarray:
    """Only where something stands well before what is behind it. A light from behind would otherwise find every fold,
    and the wall behind a thing would glow around it."""
    behind = (jump > _JUMP) & (deep > middle)
    if not behind.any():
        return np.zeros((*behind.shape, 2), np.float32)
    outside, nearest = distance_transform_edt(~behind, return_indices=True)
    distance = outside - distance_transform_edt(behind)
    down, across = np.gradient(gaussian_filter(distance, side * 0.0035))
    nearest = tuple(nearest)
    open_ = gaussian_filter(_step(0.12, 0.35, jump[nearest]), side * 0.004)
    front = deep < np.where(behind, middle, middle[nearest])
    share = np.clip(drawn.follow(front[..., None].astype(np.float32), np.ones_like(deep))[..., 0], 0, 1)
    share = _step(0.25, 0.9, share) * _step(-side * 0.005, -side * 0.001, distance)
    fades = np.exp(-((np.maximum(gaussian_filter(distance, 1.0), 0) / (side * _RIM)) ** 2)) * open_ * share
    return (-np.stack([across, down], -1) * fades[..., None]).astype(np.float32)


def _far_from(deep: np.ndarray) -> float | None:
    """The depth behind which the world lies far away: where nearly all of its outline is a jump, it does not reach the lower edge,
    and something stands before it that is more than a strip along the bottom."""
    small = _sized(deep, (300, max(16, round(300 * deep.shape[0] / deep.shape[1]))))
    low, high = minimum_filter(small, 7), maximum_filter(small, 7)
    jump = high - low
    best, found = 0.6, None
    for share in np.linspace(0.08, 0.92, 43):
        limit = float(np.quantile(small, share))
        far = small > limit
        if far[-3:].mean() > 0.15 or (~far)[: len(far) * 6 // 10].mean() < 0.03:
            continue
        rim = (far[:-1, 1:] != far[:-1, :-1]) | (far[1:, :-1] != far[:-1, :-1])
        torn = float((jump[:-1, :-1][rim] > 0.2).mean()) if rim.any() else 0.0
        if torn > best:
            best, found = torn, float(np.median(((low + high) / 2)[:-1, :-1][rim]))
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
