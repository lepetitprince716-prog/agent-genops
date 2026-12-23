"""What lies beside a drawing or a coloured picture, so that a colour is changed without a model and without finding the areas again."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from ..circle import pixels
from ..flats.areas import Areas, as_hex, of_hex
from ..flats.shading import Shade

AREAS, SHADE, LINES = ".areas.png", ".shade.png", ".lines.png"


def beside(path: Path, what: str) -> Path:
    return path.with_name(path.stem + what)


def write(path: Path, areas: Areas, shade: Shade | None, marks: np.ndarray) -> None:
    """Red, green and blue of the areas spell the number of each. The lines are laid there once more in the size of the areas, for the page."""
    _keep(beside(path, LINES), smaller_marks(marks, areas.labels.shape))
    if shade is not None:
        _keep(beside(path, SHADE), np.concatenate([shade.shadow, shade.light]))
    _keep_areas(path, areas, [])


def divide(path: Path, line: list[list[float]]) -> bool:
    """Close an outline that was left open with one more line. All lines so far count, since a figure may be open in two places."""
    with Image.open(beside(path, AREAS)) as opened:
        lines = [*json.loads(opened.text.get("closed", "[]")), line]
    with Image.open(beside(path, LINES)) as opened:
        cover = np.asarray(opened.getchannel("A"), np.float32) / 255
    areas, _ = read(path)
    divided = areas.divided(cover, lines)
    _keep_areas(path, divided, lines)
    return divided is not areas


def there(path: Path) -> bool:
    return beside(path, AREAS).is_file()


def read(path: Path) -> tuple[Areas, Shade | None]:
    with Image.open(beside(path, AREAS)) as opened:
        colours = json.loads(opened.text["colours"])
        codes = np.asarray(opened.convert("RGB"), np.int32)
    areas = Areas(codes @ np.array([65536, 256, 1], np.int32), np.stack([np.zeros(3, np.uint8), *map(of_hex, colours)]))
    if not beside(path, SHADE).is_file():
        return areas, None
    with Image.open(beside(path, SHADE)) as opened:
        both = np.asarray(opened.convert("RGB"), np.float32) / 255
    half = len(both) // 2
    return areas, Shade(both[:half], both[half:])


def smaller_marks(marks: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    if marks.shape[:2] == shape:
        return marks
    image = Image.fromarray(np.rint(marks * 255).astype(np.uint8), "RGBA").resize(shape[::-1], Image.Resampling.LANCZOS)
    return np.asarray(image, np.float32) / 255


def _keep_areas(path: Path, areas: Areas, closed: list[list[list[float]]]) -> None:
    codes = areas.labels[..., None] >> np.array([16, 8, 0]) & 255
    colours = [as_hex(colour) for colour in areas.colours[1:]]
    pixels.write(beside(path, AREAS), pixels.Pixels(codes.astype(np.uint8), texts={"colours": json.dumps(colours), "closed": json.dumps(closed)}))


def _keep(path: Path, colours: np.ndarray) -> None:
    pixels.write(path, pixels.Pixels(np.rint(colours * 255).astype(np.uint8)))
