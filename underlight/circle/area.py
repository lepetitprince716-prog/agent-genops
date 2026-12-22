"""The marked place, in plain numbers: what may change, how much of the picture the model sees, and where the edge softens."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

GRID = 16
SMALLEST_VIEW = 384


@dataclass(frozen=True)
class Box:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def rows(self) -> tuple[slice, slice]:
        return slice(self.top, self.bottom), slice(self.left, self.right)


def of(mark: np.ndarray, width: int, height: int) -> np.ndarray:
    """The area that may change, as true and false for every pixel. Everything that shows or uses a mark asks here."""
    if mark.shape != (height, width):
        mark = np.asarray(Image.fromarray(mark.astype(np.float32)).resize((width, height), Image.Resampling.BILINEAR))
    return mark > 0.5


def bounds(area: np.ndarray) -> Box:
    rows, columns = np.flatnonzero(area.any(1)), np.flatnonzero(area.any(0))
    return Box(int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1)


def view(marked: Box, width: int, height: int, around: float, pixels: int) -> tuple[Box, int, int]:
    """How much of the picture the model sees, and the size it sees it in.

    A view about as large as the model likes is taken pixel for pixel, because every change of size softens it.
    """
    wide = max(marked.width * around, marked.width + 64, SMALLEST_VIEW)
    high = max(marked.height * around, marked.height + 64, SMALLEST_VIEW)
    wide, high = max(wide, high / 2), max(high, wide / 2)
    wide, high = min(wide, width), min(high, height)
    scale = (pixels / (wide * high)) ** 0.5
    across, down = (min(round(side / GRID), whole // GRID) * GRID for side, whole in ((wide, width), (high, height)))
    if 0.85 < scale < 1.2 and across >= marked.width and down >= marked.height:
        wide, high = across, down
    else:
        across, down = (max(1, round(side * scale / GRID)) * GRID for side in (wide, high))
        wide = min(max(round(across / scale), marked.width), width)
        high = min(max(round(down / scale), marked.height), height)
    left = min(max(round((marked.left + marked.right - wide) / 2), 0), width - wide)
    top = min(max(round((marked.top + marked.bottom - high) / 2), 0), height - high)
    return Box(left, top, left + wide, top + high), across, down


def soft(area: np.ndarray, reach: float) -> np.ndarray:
    """How much of the new picture counts: nothing outside the area, all of it `reach` pixels inside its edge."""
    if area.all():
        return np.ones(area.shape, np.float32)
    deep = distance_transform_edt(area)
    reach = max(1.0, min(reach, deep.max() * 0.5))
    share = np.clip(deep / (reach + 1), 0, 1)
    return (share * share * (3 - 2 * share)).astype(np.float32)


def settled(old: np.ndarray, new: np.ndarray, area: np.ndarray) -> np.ndarray:
    """What to add to `new` so that its colours meet the picture around the area.

    Outside the area both should be the same picture; where they nearly are, the small difference is the model's
    colour shift. It is measured there and carried smoothly inwards.
    """
    step = max(1, max(area.shape) // 128)
    difference = old - new
    known = ~area & (np.abs(difference).max(2) < 0.1)
    down, across = area.shape[0] // step, area.shape[1] // step
    if not known.any() or not down or not across:
        return np.zeros_like(new)

    def small(values: np.ndarray) -> np.ndarray:
        cut = values[: down * step, : across * step]
        return cut.reshape(down, step, across, step, -1).mean((1, 3))

    weight = small(known.astype(np.float32))
    amount = small(difference * known[..., None])
    average = amount.sum((0, 1)) / weight.sum() if weight.sum() else 0
    spread = [gaussian_filter(values, (6, 6, 0), mode="nearest") for values in (amount, weight)]
    field = (spread[0] + 1e-3 * average) / (spread[1] + 1e-3)
    size = (area.shape[1], area.shape[0])
    return np.stack([np.asarray(Image.fromarray(field[..., c].astype(np.float32)).resize(size, Image.Resampling.BILINEAR)) for c in range(new.shape[2])], 2)
