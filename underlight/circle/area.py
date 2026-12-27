"""The marked place, in plain numbers: what may change, how much of the picture the model sees, and where the edge softens."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.ndimage import binary_fill_holes, binary_opening, distance_transform_edt

GRID = 16
SMALLEST_VIEW = 384
KEPT = 5 / 255
MOST_MORE = 1.5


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
    return _fitted(mark, width, height) > 0.5


def kept(mark: np.ndarray, width: int, height: int) -> np.ndarray:
    """What was marked out: it stays, however far a change spreads. A mark says it with a value close to nothing, or with a hole."""
    fitted = _fitted(mark, width, height)
    place = fitted > 0.5
    return binary_opening((fitted > KEPT / 2) & (fitted < KEPT * 2), iterations=2) | (binary_fill_holes(place) & ~place)


def _fitted(mark: np.ndarray, width: int, height: int) -> np.ndarray:
    if mark.shape == (height, width):
        return mark
    return np.asarray(Image.fromarray(mark.astype(np.float32)).resize((width, height), Image.Resampling.BILINEAR))


def bounds(area: np.ndarray) -> Box:
    rows, columns = np.flatnonzero(area.any(1)), np.flatnonzero(area.any(0))
    return Box(int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1)


def view(marked: Box, width: int, height: int, around: float, pixels: int) -> tuple[Box, int, int]:
    """How much of the picture the model sees, and the size it sees it in.

    Where the model has pixels to spare it sees up to half as much again, which costs no sharpness and lets it continue
    more of what is there. A view about as large as the model likes is taken pixel for pixel, because every change of size softens it.
    """
    wide = max(marked.width * around, marked.width + 64, SMALLEST_VIEW)
    high = max(marked.height * around, marked.height + 64, SMALLEST_VIEW)
    wide, high = max(wide, high / 2), max(high, wide / 2)
    more = min(max((pixels / (wide * high)) ** 0.5, 1), MOST_MORE)
    wide, high = wide * more, high * more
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
