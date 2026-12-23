"""How much of the new colours every spot takes, when somebody circled a place. A circle is drawn by a hand; the edge it means is the one in the picture."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, uniform_filter

from ..circle import area

LARGEST = 1600
_REACH = 0.025
_FLAT = 4e-4


def share(marked: np.ndarray, picture: np.ndarray, only_there: bool) -> np.ndarray:
    """0 to 1 for a small copy of the picture. Well inside the circle it is all one thing, well outside the other, and between them it follows the lines of the picture."""
    height, width = picture.shape[:2]
    scale = min(1, LARGEST / max(height, width))
    size = max(1, round(width * scale)), max(1, round(height * scale))
    small = np.asarray(Image.fromarray(np.rint(picture * 255).astype(np.uint8)).resize(size, Image.Resampling.BOX), np.float32) / 255
    inside = area.of(marked.astype(np.float32), *size)
    if not inside.any() or inside.all():
        there = inside.astype(np.float32)
    else:
        reach = max(2.0, _REACH * max(size))
        deep, away = distance_transform_edt(inside), distance_transform_edt(~inside)
        reach_in = min(reach, deep.max() * 0.5)
        there = np.clip((_along_the_lines(inside.astype(np.float32), small, round(reach)) - 0.1) / 0.8, 0, 1)
        there = np.where(deep >= reach_in, 1, np.where(away >= reach, 0, there))
    made = there if only_there else 1 - there
    return (np.rint(made * 255) / 255).astype(np.float32)


def on(size: tuple[int, int], shares: np.ndarray) -> np.ndarray:
    """The same for a picture of this width and height, read between its points as a graphics card does it."""
    return shares if shares.shape[::-1] == size else np.clip(np.asarray(Image.fromarray(shares).resize(size, Image.Resampling.BILINEAR)), 0, 1)


def _along_the_lines(what: np.ndarray, guide: np.ndarray, reach: int) -> np.ndarray:
    """After He, Sun and Tang 2010, Guided Image Filtering, with a grey guide: where the picture is even it blurs, at an outline it does not."""
    grey, side = guide.mean(2), 2 * reach + 1

    def mean(values: np.ndarray) -> np.ndarray:
        return uniform_filter(values, side, mode="nearest")

    middle, held = mean(grey), mean(what)
    slope = (mean(grey * what) - middle * held) / (mean(grey * grey) - middle * middle + _FLAT)
    return mean(slope) * grey + mean(held - slope * middle)
