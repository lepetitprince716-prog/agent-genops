"""What stays beside a coloured picture, so that a colour can be changed without a model and without finding the areas again."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from ..circle import pixels
from .areas import Areas, as_hex, of_hex
from .shading import Shade

ENDING = ".areas"
_SHADE = ".shade"


def write(path: Path, areas: Areas, shade: Shade | None) -> list[Path]:
    """`path` is the picture. The areas are a PNG whose red, green and blue spell the number of the area."""
    codes = areas.labels[..., None] >> np.array([16, 8, 0]) & 255
    colours = [as_hex(colour) for colour in areas.colours[1:]]
    made = [path.with_suffix(ENDING)]
    pixels.write(made[0], pixels.Pixels(codes.astype(np.uint8), texts={"colours": json.dumps(colours)}))
    if shade is not None:
        made.append(path.with_suffix(_SHADE))
        both = np.concatenate([shade.shadow, shade.light])
        pixels.write(made[1], pixels.Pixels(np.rint(both * 255).astype(np.uint8)))
    return made


def read(path: Path) -> tuple[Areas, Shade | None]:
    with Image.open(path.with_suffix(ENDING)) as opened:
        colours = json.loads(opened.text["colours"])
        codes = np.asarray(opened.convert("RGB"), np.int32)
    areas = Areas(codes @ np.array([65536, 256, 1], np.int32), np.stack([np.zeros(3, np.uint8), *map(of_hex, colours)]))
    if not (beside := path.with_suffix(_SHADE)).is_file():
        return areas, None
    with Image.open(beside) as opened:
        both = np.asarray(opened.convert("RGB"), np.float32) / 255
    half = len(both) // 2
    return areas, Shade(both[:half], both[half:])
