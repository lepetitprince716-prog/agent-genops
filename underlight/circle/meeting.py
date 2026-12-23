"""Makes a new piece meet the picture around it: the small difference in colour at the edge is carried inwards."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

_NEARLY = 0.1
_ALMOST = 0.05
_NEAR = 3.0
_BRIGHT, _LEAST = 0.4, 0.3
_LONGEST_SIDE = 640
_COARSEST = 8
_ROUNDS = 24


def settled(old: np.ndarray, new: np.ndarray, share: np.ndarray) -> np.ndarray:
    """What to add to `new` so that its colours meet the picture around the area. `share` says how much of `new` will count.

    Outside the area both should be the same picture, and what differs a little there is the model's colour shift.
    It is exact at the edge and as smooth as can be inside: a skin stretched over the edge.
    Where the pictures differ much, something really changed, and nothing is measured. In the dark a little is much: hair nearly black on a dark coat.
    A model also tends to begin its own shade right at the edge of the mark, so the rim where it fades in is measured as well.
    """
    difference = old - new
    apart = np.abs(difference).max(2)
    apart = apart / np.clip(gaussian_filter(np.maximum(old, new).max(2), _NEAR) / _BRIGHT, _LEAST, 1)
    known = np.where(share > 0, (share < 1) & (apart < _ALMOST), apart < _NEARLY)
    if not known.any():
        return np.zeros_like(new)
    return carried(difference, known)


def carried(difference: np.ndarray, known: np.ndarray) -> np.ndarray:
    """The difference where it is `known`, without its grain, and carried on smoothly to everywhere else."""
    height, width = known.shape
    values, weight = difference * known[..., None], known.astype(np.float32)[..., None]
    while max(values.shape) > _LONGEST_SIDE:
        values, weight = _halved(values), _halved(weight)
    weight = gaussian_filter(weight, (_NEAR, _NEAR, 0)) * (weight > 0)
    without_grain = gaussian_filter(values, (_NEAR, _NEAR, 0)) / np.maximum(weight, 1e-4)
    field = stretched(np.where(weight > 0, without_grain, 0), weight[..., 0] > 0).astype(np.float32)
    return _sized(field, width, height)


def stretched(values: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Fill what is not known, first roughly on a small copy, then finer: known places stay, every other becomes the middle of its neighbours."""
    if min(known.shape) <= _COARSEST:
        middle = values.sum((0, 1)) / max(known.sum(), 1)
        field, rounds = np.where(known[..., None], values, middle), _ROUNDS * 4
    else:
        small = _halved(known.astype(np.float32)[..., None])
        field = stretched(_halved(values) / np.maximum(small, 1e-6), small[..., 0] > 0)
        field = field.repeat(2, 0).repeat(2, 1)[: known.shape[0], : known.shape[1]]
        field, rounds = np.where(known[..., None], values, field), _ROUNDS
    open_places = ~known[..., None]
    for _ in range(rounds):
        around = np.pad(field, ((1, 1), (1, 1), (0, 0)), mode="edge")
        middle = (around[:-2, 1:-1] + around[2:, 1:-1] + around[1:-1, :-2] + around[1:-1, 2:]) / 4
        field = np.where(open_places, middle, field)
    return field


def _halved(values: np.ndarray) -> np.ndarray:
    height, width = values.shape[:2]
    even = np.pad(values, ((0, height % 2), (0, width % 2), (0, 0)))
    return (even[::2, ::2] + even[1::2, ::2] + even[::2, 1::2] + even[1::2, 1::2]) / 4


def _sized(field: np.ndarray, width: int, height: int) -> np.ndarray:
    return np.stack([np.asarray(Image.fromarray(field[..., c]).resize((width, height), Image.Resampling.BILINEAR)) for c in range(field.shape[2])], 2)
