"""The empty paper around what somebody drew. A model that looks at a second picture puts that picture's things there."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .aligning import moved, offset
from .areas import Areas, as_hex, find_areas, sized, strong, work_shape
from .colour import oklab
from .opening import opened
from .regions import ink_of, regions
from .splitting import split

_LARGE = 0.05
_AROUND = 0.7
_CELL = 0.02
_INK = 0.1
_SMALL = 0.002
_ALIKE = 0.06
_REACH = 60
_ACROSS = 12
_LEAK = 0.05
_GOES_ON = 0.15


def areas_on_paper(marks: np.ndarray, guide: np.ndarray, palette: np.ndarray | None = None) -> tuple[Areas, np.ndarray]:
    """What `find_areas` finds, with one colour on all empty paper of the drawing, the one `guide` has there most often. Also the guide as it is then, for its shadows."""
    guide, paper = _cleared(guide, marks)
    areas = find_areas(marks, guide, palette)
    if not paper.any():
        return areas, guide
    count = len(areas.colours)
    within = np.bincount(areas.labels[paper], minlength=count) > 0.5 * np.bincount(areas.labels.ravel(), minlength=count)
    colour = guide[paper & (strong(sized(marks[..., 3], paper.shape)) == 0)][0]
    if palette is not None:
        colour = palette[np.linalg.norm(oklab(palette) - oklab(colour[None]), axis=1).argmin()]
    name = as_hex(np.rint(colour * 255).astype(np.uint8))
    return areas.changed({str(number): name for number in np.flatnonzero(within).tolist() if number}), guide


def _cleared(guide: np.ndarray, marks: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The guide with its paper in one colour, and where that is."""
    shape = work_shape(marks.shape)
    cover = strong(sized(marks[..., 3], shape))
    unit = max(float(np.sqrt(cover.size)) / 1024, 0.5)
    labels = opened(regions(cover), cover, unit)
    paper = _empty(labels, cover, unit)
    open_ = ndimage.distance_transform_edt(cover < 0.05) > 2 * unit
    if not (paper & open_).any():
        return guide, np.zeros(shape, bool)
    as_it_was, guide = guide, np.stack([sized(guide[..., channel], shape) for channel in range(3)], -1)
    dy, dx = offset(cover > 0.5, guide)
    guide = moved(guide, -dy, -dx)
    if _changes_at_lines(np.where(paper & open_, labels, 0), guide, unit):
        return as_it_was, np.zeros(shape, bool)
    flat = _most_frequent(guide[paper & open_])
    leaked = _run_out(labels, paper, open_, cover, guide, unit)
    paper |= _between_strokes(labels, paper, open_, cover, guide, unit)
    paper &= ~leaked
    lines = cover[..., None]
    return np.where(paper[..., None], flat * (1 - lines) + _INK * lines, guide).astype(np.float32), paper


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


def _run_out(labels: np.ndarray, paper: np.ndarray, open_: np.ndarray, cover: np.ndarray, guide: np.ndarray, unit: float) -> np.ndarray:
    """Parts of the figure that lie in the paper because an outline is open: their colour goes on beyond a line in the figure, that of a sea or a flower does not."""
    share = np.bincount(labels.ravel()) / labels.size
    figure = ~paper & open_ & (share[labels] >= _SMALL)
    if not figure.any():
        return np.zeros(paper.shape, bool)
    parts = np.where(paper, split(labels, guide, cover), 0)
    away, near = ndimage.distance_transform_edt(~figure, return_indices=True)
    seen, reach = oklab(guide), 16 * unit
    alike = open_ & (away < reach) & (np.linalg.norm(seen - seen[near[0], near[1]], axis=2) < _ALIKE)
    size = np.bincount(parts.ravel()) / parts.size
    leaked = np.zeros(paper.shape, bool)
    for part in (np.flatnonzero((size[1:] > _SMALL / 2) & (size[1:] < _LEAK)) + 1).tolist():
        whole = parts == part
        edge = whole & open_ & (ndimage.distance_transform_edt(whole) < reach)
        if (whole & alike).sum() > _GOES_ON * edge.sum():
            leaked |= whole
    return leaked


def _between_strokes(labels: np.ndarray, paper: np.ndarray, open_: np.ndarray, cover: np.ndarray, guide: np.ndarray, unit: float) -> np.ndarray:
    """Small gaps in hatching that lies on the paper: what the model painted beside them goes on in them."""
    away, near = ndimage.distance_transform_edt(~(paper & open_), return_indices=True)
    asked = ~paper & (cover < 0.3) & (away < _REACH * unit)
    seen = oklab(guide)
    apart = np.linalg.norm(seen - seen[near[0], near[1]], axis=2)
    count = int(labels.max()) + 1
    size = np.bincount(labels.ravel(), minlength=count) / labels.size
    clear, alike = (np.bincount(labels[where], minlength=count) for where in (asked, asked & (apart < _ALIKE)))
    return ((size < _SMALL) & (alike > 0.6 * clear))[labels]


def _rim(plane: np.ndarray) -> np.ndarray:
    return np.concatenate([plane[0], plane[-1], plane[:, 0], plane[:, -1]])


def _most_frequent(colours: np.ndarray) -> np.ndarray:
    """The middle of the fullest neighbourhood: a sea with a gradient is one colour here, and no border between two cells splits it."""
    seen = oklab(colours[None])[0]
    count, sides = np.histogramdd(seen, [np.arange(low, high + _CELL, _CELL) for low, high in ((0, 1), (-0.4, 0.4), (-0.4, 0.4))])
    fullest = np.unravel_index(ndimage.uniform_filter(count, 3, mode="constant").argmax(), count.shape)
    centre = np.array([side[at] for side, at in zip(sides, fullest)]) + _CELL / 2
    return np.median(colours[np.abs(seen - centre).max(1) <= 1.5 * _CELL], axis=0)
