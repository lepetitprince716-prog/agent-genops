"""A model that colours a drawing draws its lines anew, and closes them. Its own areas say which colour belongs together, the drawn lines say where it ends."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .aligning import moved, offset
from .areas import Areas, areas_by_colour, sized, strong, work_shape
from .colour import oklab
from .graph import pairs
from .matching import matched
from .painting import paint
from .paper import empty_paper, most_frequent
from .regions import regions
from .splitting import split

_INK = 0.1
_THIN = 4.5
_UNDRAWN = 0.25
_OTHER = 0.12
_STICK = 30


def areas_redrawn(marks: np.ndarray, guide: np.ndarray, palette: np.ndarray | None = None, ground: bool = True, like: np.ndarray | None = None) -> tuple[Areas, np.ndarray]:
    """The areas of a drawing that a model drew and coloured anew, in flat colours. Without `ground` its empty paper gets one colour, the one it has there most often. With `like`, colours that this other picture does not have are exchanged for its own.

    Also the picture as it is then, for its shadows."""
    shape = work_shape(marks.shape)
    cover = strong(sized(marks[..., 3], shape))
    unit = max(float(np.sqrt(cover.size)) / 1024, 0.5)
    guide = np.stack([sized(guide[..., channel], shape) for channel in range(3)], -1)
    dy, dx = offset(cover > 0.5, guide)
    guide = moved(guide, -dy, -dx)
    lines = _lines(guide, unit)
    painted = split(regions(lines), guide, lines, shaded=False)
    colours = np.zeros((int(painted.max()) + 1, 3), np.float32)
    colours[painted.ravel()] = paint(painted, guide, palette, lines=lines, shaded=False).reshape(-1, 3)
    parts, colours = _fitted(painted, colours, guide, lines, cover, unit)
    clear = None if ground else empty_paper(parts, colours, guide, cover, unit)
    if clear is not None and clear[parts].any():
        paper = clear[parts]
        colour = most_frequent(guide[paper & (np.maximum(cover, lines) < 0.05)])
        colours[clear] = colour if palette is None else palette[np.linalg.norm(oklab(palette) - oklab(colour[None]), axis=1).argmin()]
        ink = cover[..., None]
        guide = np.where(paper[..., None], colours[parts] * (1 - ink) + _INK * ink, guide).astype(np.float32)
    if like is not None and palette is None:
        colours, guide = _after(colours, parts, like, clear, guide)
    return areas_by_colour(np.rint(colours[parts] * 255).astype(np.uint8), cover, unit), guide


def _after(colours: np.ndarray, parts: np.ndarray, like: np.ndarray, clear: np.ndarray | None, guide: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The colours and the picture they come from, both after another picture. Its shadows stay as strong as they were."""
    used, which = np.unique(colours, axis=0, return_inverse=True)
    which = which.ravel()
    sizes = np.bincount(which, np.bincount(parts.ravel(), minlength=len(colours)), len(used))
    stays = np.bincount(which, clear, len(used)) > 0 if clear is not None else np.zeros(len(used), bool)
    there = sizes > 0
    fresh = used.copy()
    fresh[there] = matched(used[there], sizes[there], like, stays[there])
    changed = fresh[which]
    moved_on = (changed != colours).any(1)[parts][..., None]
    light = (guide.mean(2, keepdims=True) + _INK) / (colours[parts].mean(2, keepdims=True) + _INK)
    return changed, np.where(moved_on, changed[parts] * light, guide).clip(0, 1).astype(np.float32)


def _fitted(painted: np.ndarray, colours: np.ndarray, guide: np.ndarray, lines: np.ndarray, cover: np.ndarray, unit: float) -> tuple[np.ndarray, np.ndarray]:
    """The part each point belongs to, once the borders have moved onto the drawn lines, and the colours of all parts."""
    both = np.maximum(cover, lines)
    cells = regions(both)
    most = _majority(cells, painted, both < 0.3)
    depth = np.zeros(len(most))
    np.maximum.at(depth, cells.ravel(), ndimage.distance_transform_edt(both < 0.5).ravel())
    thin = depth < _THIN * unit
    slivers = _across_undrawn(cells, thin, cover, unit)
    for sliver, neighbour in slivers.items():
        most[sliver] = most[neighbour]
    thin_ones = thin.copy()
    thin_ones[list(slivers)] = False
    most, colours = _with_sticks(cells, most, colours, thin_ones, guide, both < 0.15, unit)
    seen = np.where(~thin[cells] & _deep(painted, unit), painted, 0)
    near = ndimage.distance_transform_edt(seen == 0, return_distances=False, return_indices=True)
    nearest, same = seen[near[0], near[1]], cells[near[0], near[1]] == cells
    return np.where(~thin[cells] & same & (nearest > 0), nearest, most[cells]), colours


def _with_sticks(cells: np.ndarray, most: np.ndarray, colours: np.ndarray, thin: np.ndarray, guide: np.ndarray, clear: np.ndarray, unit: float) -> tuple[np.ndarray, np.ndarray]:
    """A stick between two lines is too thin to be a part of its own in the picture, but it has a colour of its own."""
    count = len(most)
    room = np.bincount(cells[clear], minlength=count)
    mean = np.stack([np.bincount(cells[clear], guide[..., channel][clear], count) for channel in range(3)], 1) / np.maximum(room, 1)[:, None]
    own, known = oklab(mean[None].astype(np.float32))[0], oklab(colours[None])[0]
    other = np.linalg.norm(own - known[most], axis=1) > _OTHER
    sticks = np.flatnonzero(thin & other & (room > _STICK * unit**2))
    if not sticks.size:
        return most, colours
    used = np.unique(most)
    away = np.linalg.norm(own[sticks][:, None] - known[used], axis=2)
    good = away.min(1) < _OTHER / 2
    sticks, closest = sticks[good], used[away.argmin(1)[good]]
    most = most.copy()
    most[sticks] = len(colours) + np.arange(len(sticks))
    return most, np.concatenate([colours, colours[closest]])


def _across_undrawn(cells: np.ndarray, thin: np.ndarray, cover: np.ndarray, unit: float) -> dict[int, int]:
    """Slivers between a drawn line and the same line as the model drew it, each with the area on their undrawn side."""
    bare = (ndimage.maximum_filter(cover, 2 * round(unit) + 1) < 0.3).astype(np.float32)
    low, high, undrawn = pairs(cells, bare, np.add)
    _, _, length = pairs(cells, np.ones_like(bare), np.add)
    whole = np.bincount(low, length, len(thin)) + np.bincount(high, length, len(thin))
    best: dict[int, tuple[float, int]] = {}
    for a, b, open_ in zip(low.tolist(), high.tolist(), undrawn.tolist()):
        for one, other in ((a, b), (b, a)):
            if thin[one] and not thin[other] and open_ > _UNDRAWN * whole[one] and open_ > best.get(one, (0.0, 0))[0]:
                best[one] = open_, other
    return {one: other for one, (_, other) in best.items()}


def _lines(guide: np.ndarray, unit: float) -> np.ndarray:
    tone = guide.max(2)
    span = 2 * int(round(5 * unit)) + 3
    return np.clip(2.2 * (ndimage.grey_closing(tone, (span, span)) - tone), 0, 1).astype(np.float32)


def _majority(cells: np.ndarray, parts: np.ndarray, clear: np.ndarray) -> np.ndarray:
    count, wide = int(cells.max()) + 1, int(parts.max()) + 1
    most = np.zeros(count, np.int64)
    for where in (np.ones(cells.shape, bool), clear):
        key, votes = np.unique(cells[where].astype(np.int64) * wide + parts[where], return_counts=True)
        order = np.argsort(votes, kind="stable")
        most[key[order] // wide] = key[order] % wide
    return most


def _deep(parts: np.ndarray, unit: float) -> np.ndarray:
    seam = np.zeros(parts.shape, bool)
    seam[1:] |= parts[1:] != parts[:-1]
    seam[:, 1:] |= parts[:, 1:] != parts[:, :-1]
    return ndimage.distance_transform_edt(~seam) > 2 * unit if seam.any() else ~seam
