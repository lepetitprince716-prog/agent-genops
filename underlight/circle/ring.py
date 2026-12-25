"""A line around the mark, for a model that is told in words what to do there. It is never part of the picture."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_fill_holes, distance_transform_edt, find_objects, label
from scipy.spatial import ConvexHull, QhullError

COLOUR = np.array((1, 0, 2 / 3), np.float32)
WIDTH = 9
_SOME, _MOST, _THIN, _BESIDE = 0.08, 0.45, 7, 3
_LITTLE_MORE = 1.5


def drawn(piece: np.ndarray, marked: np.ndarray) -> np.ndarray:
    shown = piece.copy()
    shown[_line(marked)] = COLOUR
    return shown


def gone(before: np.ndarray, after: np.ndarray, marked: np.ndarray) -> np.ndarray:
    """`after` without what the model left of the line, and without a line it drew anew elsewhere. A thing that is magenta itself is thicker than a line and stays."""
    of_line, found = _of_line(before, after)
    left = _thin(found) & _near(_line(marked), _BESIDE) | _anew(of_line, found, _size(marked) / 3)
    if not left.any():
        return after
    of_line = np.where(_near(left, _BESIDE * 2), of_line, 0)[..., None]
    under = (after - of_line * COLOUR) / (1 - np.minimum(of_line, 0.6))
    return under + (before - under) * np.clip(of_line / 0.3 - 1, 0, 1)


def _of_line(before: np.ndarray, after: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How much of every pixel is the line, over what was there before or over something new, and where that is sure."""
    way = COLOUR - before
    over_old = ((after - before) * way).sum(2) / np.maximum((way * way).sum(2), 0.05)
    fits = np.abs(after - before - over_old[..., None] * way).max(2) < 0.03 + 0.3 * over_old
    over_new = np.minimum(_tint(after), _tint(after) - _tint(before)) / _tint(COLOUR)
    of_line = np.clip(np.where(fits, over_old, over_new), 0, 1)
    return of_line, of_line > _SOME


def _anew(of_line: np.ndarray, found: np.ndarray, long: float) -> np.ndarray:
    """A long curve in the colour of the line that is thin from end to end, and with it every short piece of one."""
    thin = _thin(found)
    apart, _ = label(found, np.ones((3, 3)))
    taken, longest = np.zeros(found.shape, bool), 0
    for number, place in enumerate(find_objects(apart), 1):
        one = apart[place] == number
        clear = one & (of_line[place] > _MOST)
        if clear.any() and thin[place][one].all():
            taken[place] |= one & _near(clear, _BESIDE)
            longest = max(longest, *one.shape)
    return taken if longest >= long else np.zeros(found.shape, bool)


def _line(marked: np.ndarray) -> np.ndarray:
    """One line without dents, also around strokes of a brush: a model does not take a wavy one for a frame, wipes it out and does nothing. Where the mark runs to the edge of the view, the line runs along the edge."""
    gap = round(_size(marked) / 2) + 1
    whole = binary_fill_holes(_deep(_near(np.pad(marked, gap * 2), gap), gap)[gap * 2:-gap * 2, gap * 2:-gap * 2] | marked)
    apart, count = label(whole, np.ones((3, 3)))
    for number in range(1, count + 1):
        whole |= _without_dents(apart == number)
    along = np.ones(marked.shape, bool)
    along[WIDTH:-WIDTH, WIDTH:-WIDTH] = False
    return _near(whole, WIDTH) & ~whole | whole & along


def _without_dents(place: np.ndarray) -> np.ndarray:
    """A mark that bends far, along a river or round a face, keeps its bend."""
    rows, columns = np.nonzero(place & ~_deep(place, 1))
    points = np.stack([columns, rows], 1)
    try:
        corners = points[ConvexHull(points).vertices]
    except (QhullError, ValueError):
        return place
    drawn_out = Image.new("1", place.shape[::-1])
    ImageDraw.Draw(drawn_out).polygon([(int(x), int(y)) for x, y in corners], fill=1)
    filled = np.asarray(drawn_out) | place
    return filled if filled.sum() <= _LITTLE_MORE * place.sum() else place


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
