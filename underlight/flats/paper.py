"""The empty paper around what somebody drew. A model that looks at a second picture puts that picture's things there."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .colour import oklab
from .opening import opened
from .regions import ink_of, regions

_LARGE = 0.05
_AROUND = 0.7
_CELL = 0.02
_ALIKE = 0.06
_SAME = 0.02
_ACROSS = 12
_DRAWN = 0.5
_WHOLE = 0.03
_SMALL = 0.002
_REACH = 60
_CLEARLY = 0.02
_HATCHED = 0.25


def empty_paper(parts: np.ndarray, flat: np.ndarray, guide: np.ndarray, cover: np.ndarray, unit: float) -> np.ndarray | None:
    """Which of the parts a model painted lie on empty paper, by their number. None where the background is drawn.

    An outline is often open, so an arm may lie on what looks like paper. Drawn lines go around an arm; around a flower that the model added there are none."""
    labels = opened(regions(cover), cover, unit)
    paper = _empty(labels, cover, unit)
    open_ = paper & (ndimage.distance_transform_edt(cover < 0.05) > 2 * unit)
    if not open_.any() or _changes_at_lines(np.where(open_, labels, 0), guide, unit):
        return None
    count, whole = len(flat), parts.size
    size = np.bincount(parts.ravel(), minlength=count)
    within = np.bincount(parts[paper], minlength=count)
    drawn, on_paper = _borders(parts, count, cover, paper, unit)
    lies_there = (within > 0.5 * np.maximum(size, 1)) | (on_paper > 0.5) & (drawn < _DRAWN)
    clear = lies_there & ((drawn < _DRAWN) | (within > _WHOLE * whole))
    figure, seen = ~lies_there & (size > _SMALL * whole), oklab(flat[None])[0]
    large, middling = (seen[clear & (within > share * whole)] for share in (_WHOLE, _SMALL))
    clear |= lies_there & ((_nearest(seen, large) < _SAME) | (_nearest(seen, middling) < _SAME) & (_nearest(seen, seen[figure]) > _SAME))
    clear |= lies_there & (size < _SMALL * whole) & (_nearest(seen, seen[clear & (size > 0)]) + _CLEARLY < _nearest(seen, seen[figure]))
    clear |= lies_there & _apart(parts, clear, figure)
    return clear | _between_strokes(parts, seen, clear, size, cover, unit)


def most_frequent(colours: np.ndarray) -> np.ndarray:
    """The middle of the fullest neighbourhood: a sea with a gradient is one colour here, and no border between two cells splits it."""
    seen = oklab(colours[None])[0]
    count, sides = np.histogramdd(seen, [np.arange(low, high + _CELL, _CELL) for low, high in ((0, 1 + _CELL), (-0.4, 0.4), (-0.4, 0.4))])
    fullest = np.unravel_index(ndimage.uniform_filter(count, 3, mode="constant").argmax(), count.shape)
    centre = np.array([side[at] for side, at in zip(sides, fullest)]) + _CELL / 2
    return np.median(colours[np.abs(seen - centre).max(1) <= 1.5 * _CELL], axis=0)


def _empty(labels: np.ndarray, cover: np.ndarray, unit: float) -> np.ndarray:
    """The large areas at the edge, when together they go most of the way around. Those of a drawn street do not."""
    share = np.bincount(labels.ravel()) / labels.size
    rim = _rim(labels)[~_rim(ink_of(cover, unit))]
    large = [number for number in np.unique(rim).tolist() if share[number] >= _LARGE]
    if not large or np.isin(rim, large).mean() < _AROUND:
        return np.zeros(labels.shape, bool)
    return np.isin(labels, large)


def _changes_at_lines(labels: np.ndarray, guide: np.ndarray, unit: float) -> bool:
    """Wall and floor meet at a drawn line and differ there. Across a fold in the paper the model paints on."""
    step, alike, met = max(4, round(_ACROSS * unit)), 0, 0
    seen = oklab(guide)
    for here, there in ((np.s_[step:], np.s_[:-step]), (np.s_[:, step:], np.s_[:, :-step])):
        across = (labels[here] > 0) & (labels[there] > 0) & (labels[here] != labels[there])
        met += int(across.sum())
        alike += int((np.linalg.norm(seen[here][across] - seen[there][across], axis=1) < _ALIKE).sum())
    return alike < 0.5 * met


def _borders(parts: np.ndarray, count: int, cover: np.ndarray, paper: np.ndarray, unit: float) -> tuple[np.ndarray, np.ndarray]:
    """How much of the border of each part runs along drawn lines, and how much over paper."""
    near = ndimage.distance_transform_edt(cover < 0.4) < 4 * unit
    border = ndimage.maximum_filter(parts, 3) != ndimage.minimum_filter(parts, 3)
    whole = np.maximum(np.bincount(parts[border], minlength=count), 1)
    drawn, on_paper = (np.bincount(parts[border & where], minlength=count) / whole for where in (near, paper))
    return drawn, on_paper


def _nearest(seen: np.ndarray, others: np.ndarray) -> np.ndarray:
    others = np.unique(others, axis=0)
    return np.linalg.norm(seen[:, None] - others, axis=2).min(1) if len(others) else np.full(len(seen), np.inf)


def _apart(parts: np.ndarray, clear: np.ndarray, figure: np.ndarray) -> np.ndarray:
    """What touches no figure, not even over other parts."""
    islands, _ = ndimage.label(~clear[parts])
    held = np.unique(islands[figure[parts]])
    touches = np.bincount(parts[np.isin(islands, held[held > 0])], minlength=len(clear)) > 0
    return ~touches


def _between_strokes(parts: np.ndarray, seen: np.ndarray, clear: np.ndarray, size: np.ndarray, cover: np.ndarray, unit: float) -> np.ndarray:
    """Hatching that lies on the paper: what the model painted beside it goes on between its strokes."""
    grounds = np.flatnonzero(clear & (size > _SMALL * parts.size))
    hatched = np.bincount(parts.ravel(), cover.ravel(), len(size)) > _HATCHED * size
    goes_on = np.zeros(len(size), bool)
    for colour in np.unique(seen[grounds], axis=0):
        away = np.linalg.norm(seen - colour, axis=1)
        asked = ~clear & ((size < _SMALL * parts.size) & (away < _ALIKE) | hatched & (size < _WHOLE * parts.size) & (away < _SAME))
        if asked.any():
            ground = np.isin(parts, grounds[(seen[grounds] == colour).all(1)])
            beside = asked[parts] & (ndimage.distance_transform_edt(~ground) < _REACH * unit)
            goes_on |= asked & (np.bincount(parts[beside], minlength=len(size)) > 0.6 * size)
    return goes_on


def _rim(plane: np.ndarray) -> np.ndarray:
    return np.concatenate([plane[0], plane[-1], plane[:, 0], plane[:, -1]])
