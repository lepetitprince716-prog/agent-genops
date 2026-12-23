"""What became of a picture: which places kept their drawing, which only have another light or colour, which were drawn anew."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import find_objects, gaussian_filter, label, maximum_filter, minimum_filter, uniform_filter

from .pixels import LUMA, as_picture, resize, same_size, within

WORK_SIDE = 640
REACH = 2
WINDOW = 9.0
FLOOR = 0.012
OTHER_DRAWING = (0.35, 0.62)
OTHER_COLOUR = (0.035, 0.09)
SMALLEST = 0.002


@dataclass(frozen=True)
class Place:
    """Somewhere it is no longer the same; box is (left, top, right, bottom) in shares of the picture, `share` how much of it that is."""

    box: tuple[float, float, float, float]
    share: float


@dataclass(frozen=True)
class Moved:
    """Maps from 0 to 1, as large as the picture. `redrawn`: other lines and shapes. `recoloured`: another colour or light.
    `places` are where it was drawn anew, `changed` where it was either; the largest first."""

    redrawn: np.ndarray
    recoloured: np.ndarray
    places: tuple[Place, ...]
    changed: tuple[Place, ...]

    def within(self, box: tuple[float, float, float, float]) -> tuple[float, float]:
        """How much of a box, given in shares of the picture, was drawn anew and how much has another colour."""
        height, width = self.redrawn.shape
        left, top, right, bottom = (round(share * side) for share, side in zip(box, (width, height, width, height)))
        inside = np.s_[top:max(bottom, top + 1), left:max(right, left + 1)]
        return float((self.redrawn[inside] > 0.5).mean()), float((self.recoloured[inside] > 0.5).mean())


def _ramp(value: np.ndarray, low: float, high: float) -> np.ndarray:
    share = np.clip((value - low) / (high - low), 0.0, 1.0)
    return share * share * (3 - 2 * share)


def _run_of_lines(picture: np.ndarray) -> np.ndarray:
    """Which way the lines run and how strong they are beside what is around them, so that a line in the dark counts as much as one in the sun.

    A line keeps its sign here when light and dark change places.
    """
    down, across = np.gradient(gaussian_filter(picture @ LUMA, 1.0, mode="nearest"))
    steep = np.hypot(down, across)
    around = gaussian_filter(steep, WINDOW, mode="nearest")
    strength = steep / (steep + around + FLOOR * 0.5)
    length = np.maximum(steep, 1e-6)
    return np.stack([(across**2 - down**2) / length**2, 2 * across * down / length**2]) * strength


def _likeness(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """The best match within a few pixels: a model never puts a line back exactly where it was."""

    def around(field: np.ndarray) -> np.ndarray:
        return gaussian_filter(field, WINDOW / 1.5, mode="nearest")

    own = around((first**2).sum(0))
    best = np.zeros(own.shape, np.float32)
    for down in range(-REACH, REACH + 1):
        for across in range(-REACH, REACH + 1):
            other = np.roll(second, (down, across), (1, 2))
            alike = around((first * other).sum(0))
            both = own + around((other**2).sum(0))
            best = np.maximum(best, (2 * alike + 0.02) / (both + 0.02))
    return best


def _apart(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """How far a colour lies outside the ones that were there or right beside it, so that an edge that moved a little is no other colour."""
    first, second = (gaussian_filter(picture, (1.5, 1.5, 0), mode="nearest") for picture in (first, second))
    near = (2 * REACH + 1, 2 * REACH + 1, 1)
    return np.maximum(np.maximum(second - maximum_filter(first, near), minimum_filter(first, near) - second), 0).max(2)


def moved(before: np.ndarray, after: np.ndarray) -> Moved:
    before, after = as_picture(before, "before"), as_picture(after, "after")
    same_size(before, after, "before and after")
    full = before.shape[:2]
    size = within(full, WORK_SIDE)
    small, new = resize(before, size), resize(after, size)
    alike = _likeness(_run_of_lines(small), _run_of_lines(new))
    redrawn = 1 - _ramp(alike, *OTHER_DRAWING)
    recoloured = _ramp(_apart(small, new), *OTHER_COLOUR)
    return Moved(np.clip(resize(redrawn, full), 0, 1), np.clip(resize(recoloured, full), 0, 1), _places(redrawn), _places(np.maximum(redrawn, recoloured)))


def _places(map: np.ndarray) -> tuple[Place, ...]:
    labels, _ = label(uniform_filter(map, 5) > 0.5)
    found = []
    for index, (rows, columns) in enumerate(find_objects(labels), 1):
        share = float((labels[rows, columns] == index).mean() * (rows.stop - rows.start) * (columns.stop - columns.start) / labels.size)
        if share >= SMALLEST:
            height, width = labels.shape
            found.append(Place((columns.start / width, rows.start / height, columns.stop / width, rows.stop / height), share))
    return tuple(sorted(found, key=lambda place: -place.share))
