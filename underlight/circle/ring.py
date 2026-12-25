"""A line around the mark, for a model that is told in words what to do there. It is never part of the picture."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_fill_holes, distance_transform_edt, find_objects, gaussian_filter, label

COLOUR = np.array((1, 0, 2 / 3), np.float32)
WIDTH = 9
_TINTED, _PURE, _THIN, _BESIDE = 0.06, 0.4, 7, 3


def drawn(piece: np.ndarray, marked: np.ndarray) -> np.ndarray:
    shown = piece.copy()
    shown[_line(marked)] = COLOUR
    return shown


def gone(before: np.ndarray, after: np.ndarray, marked: np.ndarray) -> np.ndarray:
    """`after` without what the model left of the line, and without a line it drew anew elsewhere. A thing that is magenta itself is thicker than a line and stays."""
    tint = _tint(after)
    more = tint - _tint(before)
    left = _thin(more > _TINTED) & _near(_line(marked), _BESIDE) | _anew(np.minimum(tint, more), _size(marked) / 3)
    if not left.any():
        return after
    share = gaussian_filter(_near(left, _BESIDE * 2).astype(np.float32), _BESIDE / 2)[..., None]
    return after + (before - after) * share


def _anew(tint: np.ndarray, long: float) -> np.ndarray:
    """A long curve in the colour of the line that is thin from end to end, and with it every short piece of one."""
    magenta = tint > _TINTED
    thin = _thin(magenta)
    apart, _ = label(magenta, np.ones((3, 3)))
    found, longest = np.zeros(apart.shape, bool), 0
    for number, place in enumerate(find_objects(apart), 1):
        one = apart[place] == number
        pure = one & (tint[place] > _PURE)
        if pure.any() and thin[place][one].all():
            found[place] |= one & _near(pure, _BESIDE)
            longest = max(longest, *one.shape)
    return found if longest >= long else np.zeros(apart.shape, bool)


def _line(marked: np.ndarray) -> np.ndarray:
    """One smooth line, also around strokes of a brush: a model does not take a wavy one for a frame and draws its own. Where the mark runs to the edge of the view, the line runs along the edge."""
    gap = round(_size(marked) / 2) + 1
    whole = binary_fill_holes(_deep(_near(np.pad(marked, gap * 2), gap), gap)[gap * 2:-gap * 2, gap * 2:-gap * 2] | marked)
    along = np.ones(marked.shape, bool)
    along[WIDTH:-WIDTH, WIDTH:-WIDTH] = False
    return _near(whole, WIDTH) & ~whole | whole & along


def _size(marked: np.ndarray) -> float:
    return float(marked.sum()) ** 0.5


def _tint(colours: np.ndarray) -> np.ndarray:
    return np.minimum(colours[..., 0], colours[..., 2]) - colours[..., 1]


def _thin(place: np.ndarray) -> np.ndarray:
    return place & ~_near(_deep(place, _THIN), _THIN)


def _near(place: np.ndarray, reach: float) -> np.ndarray:
    return distance_transform_edt(~place) <= reach if place.any() else place


def _deep(place: np.ndarray, reach: float) -> np.ndarray:
    return distance_transform_edt(place) > reach if not place.all() else place
