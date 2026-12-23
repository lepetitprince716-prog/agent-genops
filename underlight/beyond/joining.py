"""Where the new part begins: no step in colour, and nothing of the mirrored paper left.

`circle.meeting` carries a small difference inwards from the picture around a mark. Here nothing lies on the far side,
so what the old picture would go on to be, a few pixels beyond its edge, stands in for it.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter

from ..circle import meeting

_RIM = 12
"""So many pixels beyond the edge are held against what the old picture leads to."""
_STEP = 0.16
"""A larger difference is a thing that begins there, not a shade."""
_CALM = 0.08
"""Where the old picture has a line near its edge, nobody can tell what it leads to."""
_NEAR = 4
_BROAD = 1 / 36
"""Of the shorter side: what is broader than this is colour and light, and stays."""


def ring(known: np.ndarray, drawn: np.ndarray, new: np.ndarray) -> np.ndarray:
    """What to add to `drawn` so that its colours go on from `known`, which is mirrored where it is new."""
    away, nearest = distance_transform_edt(new, return_indices=True)
    rim = new & (away <= _RIM)
    edge = _smooth(known, ~new)[tuple(nearest[:, rim])]
    led = known.copy()
    led[rim] = 2 * edge - known[rim]
    near = ~new | rim
    apart = _smooth(led - drawn, near)
    other = np.abs(gaussian_filter(led - drawn, (1, 1, 0))).max(2) > _STEP
    other[rim] |= np.abs(led[rim] - edge).max(1) > _CALM
    seen = near & ~maximum_filter(other & near, 4 * _NEAR + 1)
    return meeting.carried(apart, seen) if seen.any() else np.zeros_like(drawn)


def tile(rough: np.ndarray, drawn: np.ndarray) -> np.ndarray:
    """What to add to `drawn` so that it keeps the broad colours of the ring it goes over."""
    broad = min(drawn.shape[:2]) * _BROAD
    return gaussian_filter(rough - drawn, (broad, broad, 0), truncate=2.5)


def _smooth(values: np.ndarray, where: np.ndarray) -> np.ndarray:
    """The middle of what lies near and counts."""
    weight = gaussian_filter(where.astype(np.float32), _NEAR, truncate=2)[..., None]
    return gaussian_filter(values * where[..., None], (_NEAR, _NEAR, 0), truncate=2) / np.maximum(weight, 1e-4)
