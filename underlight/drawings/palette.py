from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from ..flats.areas import as_hex
from ..flats.colour import oklab

_APART = 0.055


def main_colours(path: Path, most: int = 16) -> list[str]:
    with Image.open(path) as opened:
        return main_colours_of(opened.convert("RGB"), most)


def main_colours_of(image: Image.Image, most: int = 16) -> list[str]:
    """The colours a picture is made of, the largest first. Small strong ones count more than their size."""
    image = image.copy()
    image.thumbnail((400, 400))
    few = image.quantize(64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    colours = np.array(few.getpalette(), np.uint8).reshape(-1, 3)
    count = np.bincount(np.asarray(few).ravel(), minlength=len(colours))[: len(colours)]
    seen = oklab(colours[None].astype(np.float32) / 255)[0]
    weight = count / count.sum() * (1 + 12 * np.hypot(seen[:, 1], seen[:, 2]))
    chosen: list[int] = []
    for one in np.argsort(-weight).tolist():
        if count[one] and all(np.linalg.norm(seen[one] - seen[other]) > _APART for other in chosen):
            chosen.append(one)
        if len(chosen) == most:
            break
    return [as_hex(colours[one]) for one in chosen]
