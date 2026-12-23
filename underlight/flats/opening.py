"""Areas that ran together because an outline was left open: closed over wider gaps, or where somebody drew the missing bit."""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy import ndimage as ndi

from .closing import draw_between
from .graph import compact
from .regions import ink_of, regions

Line = Sequence[Sequence[float]]
_GAPS = (30, 60)
_LARGE = 0.45
_FOUND = 0.08
_WORTH = 0.003


def opened(labels: np.ndarray, cover: np.ndarray, unit: float) -> np.ndarray:
    """An area that takes in the paper and most of the sheet is looked at again with wider gaps closed, until something large comes off it."""
    share = np.bincount(labels.ravel()) / labels.size
    rim = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    large = [number for number in rim.tolist() if share[number] > _LARGE]
    if not large:
        return labels
    whole = labels == large[0]
    for gap in _GAPS:
        within = compact(np.where(whole, regions(cover, gap * unit), 0))
        size = np.bincount(within.ravel()) / labels.size
        size[0] = 0
        parts = np.flatnonzero(size >= _WORTH)
        if len(parts) < 2 or size[parts].sum() - size.max() < _FOUND:
            continue
        return _shared(labels, whole, np.where(np.isin(within, parts), within, 0), int(size.argmax()))[0]
    return labels


def parted(labels: np.ndarray, cover: np.ndarray, lines: Sequence[Line]) -> tuple[np.ndarray, dict[int, int]]:
    """`labels` divided along `lines`, whose points go from 0 to 1. The largest part keeps its number; the others are numbered on, each told with the one it came from."""
    unit = max(float(np.sqrt(labels.size)) / 1024, 0.5)
    ink = ink_of(cover, unit)
    wall = np.zeros(labels.shape, bool)
    for line in lines:
        _lay(wall, ink, np.asarray(line, float)[:, ::-1] * (np.array(labels.shape) - 1), 24 * unit)
    beside = ndi.binary_dilation(wall, np.ones((3, 3)), 2)
    came: dict[int, int] = {}
    for number in np.unique(labels[wall]).tolist():
        whole = labels == number
        rooms, _ = ndi.label(whole & ~ink & ~wall)
        size = np.bincount(rooms.ravel())
        near = [room for room in np.unique(rooms[beside & whole]).tolist() if room and size[room] >= 40 * unit**2]
        if len(near) < 2:
            continue
        labels, new = _shared(labels, whole, np.where(np.isin(rooms, near), rooms, 0), max(near, key=size.__getitem__))
        came |= dict.fromkeys(new, number)
    return labels, came


def _shared(labels: np.ndarray, whole: np.ndarray, parts: np.ndarray, keeps: int) -> tuple[np.ndarray, list[int]]:
    """Every pixel of `whole` goes to the nearest of its parts."""
    nearest = ndi.distance_transform_edt(parts == 0, return_distances=False, return_indices=True)
    parts = np.where(whole, parts[nearest[0], nearest[1]], 0)
    labels, last, new = labels.copy(), int(labels.max()), []
    for part in np.unique(parts[whole]).tolist():
        if part != keeps:
            last += 1
            labels[parts == part] = last
            new.append(last)
    return labels, new


def _lay(wall: np.ndarray, ink: np.ndarray, points: np.ndarray, reach: float) -> None:
    """A hand stops a little before the line it means, so both ends go on to the nearest ink."""
    rows, columns = np.nonzero(ink)
    ends = []
    for end in (points[0], points[-1]):
        away = np.hypot(rows - end[0], columns - end[1])
        ends.append(np.array([rows[away.argmin()], columns[away.argmin()]], float) if away.size and away.min() <= reach else end)
    points = np.concatenate([ends[:1], points, ends[1:]])
    draw_between(wall, points[:-1], points[1:])
