from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi

LUMA = np.array([0.299, 0.587, 0.114], np.float32)
DIRECTIONS = 8


@dataclass(frozen=True)
class Scale:
    """Pixel sizes for one picture; `unit` is 1 for a picture with about one megapixel."""

    unit: float

    @classmethod
    def of(cls, shape: tuple[int, ...]) -> "Scale":
        return cls(float(np.sqrt(shape[0] * shape[1]) / 1024))

    def px(self, size: float, least: int = 1) -> int:
        return max(least, int(round(size * self.unit)))


@dataclass(frozen=True)
class Ridge:
    depth: np.ndarray
    along: np.ndarray


def smoothstep(x: np.ndarray, low: float, high: float) -> np.ndarray:
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def soften(x: np.ndarray, sigma: float) -> np.ndarray:
    return x if sigma < 0.3 else ndi.gaussian_filter(x, sigma, mode="nearest")


def offset(direction: int, distance: float) -> tuple[int, int]:
    angle = np.pi * direction / DIRECTIONS
    return int(round(distance * np.sin(angle))), int(round(distance * np.cos(angle)))


class Shifted:
    """Reads a picture at integer offsets without copying, repeating its border."""

    def __init__(self, picture: np.ndarray, reach: int) -> None:
        self._padded = np.pad(picture, reach, mode="edge")
        self._reach = reach
        self._shape = picture.shape

    def at(self, dy: int, dx: int) -> np.ndarray:
        r, (h, w) = self._reach, self._shape
        return self._padded[r + dy:r + dy + h, r + dx:r + dx + w]


def steps(limit: float, count: int) -> list[float]:
    return sorted({max(2.0, round(float(s), 1)) for s in np.geomspace(2, max(2, limit), count)})


def dark_ridge(light: np.ndarray, widest: float, length: float) -> Ridge:
    """How much darker each pixel is than both sides of a stroke through it.

    A plain step between two colours has a darker pixel on one side only, so it scores zero.
    Colour enclosed by two darker lines is discounted, and so are corners of large shapes,
    because the contrast has to continue along the stroke.
    `along` is the contrast relative to the surroundings, averaged along the stroke.
    """
    h, w = light.shape
    distances = steps(widest, 6)
    shifted = Shifted(light, int(np.ceil(max(distances))) + 1)
    depth = np.zeros((h, w), np.float32)
    along = np.zeros((h, w), np.float32)
    half = max(3, int(round(length / 2)))
    samples = sorted({int(round(t)) for t in np.linspace(-half, half, 9)})
    for k in range(DIRECTIONS):
        side = np.full((h, w), -1.0, np.float32)
        left = light.copy()
        right = light.copy()
        for d in [1.0] + distances:
            dy, dx = offset(k, d)
            one, other = shifted.at(dy, dx), shifted.at(-dy, -dx)
            np.minimum(left, one, out=left)
            np.minimum(right, other, out=right)
            np.maximum(side, np.minimum(one, other), out=side)
        enclosed = light - np.maximum(left, right)
        contrast = np.maximum(side - light - 2.5 * enclosed, 0)
        run = Shifted(contrast, half + 1)
        mean = np.zeros((h, w), np.float32)
        ceiling = 1.5 * contrast
        for t in samples:
            dy, dx = offset(k, t)
            mean += np.minimum(run.at(dx, -dy), ceiling)
        mean /= len(samples)
        np.maximum(along, mean / (np.maximum(side, light) + 0.2), out=along)
        np.maximum(depth, np.minimum(contrast, 2.2 * mean), out=depth)
    return Ridge(depth, along)


def hysteresis(score: np.ndarray, low: float, high: float, shortest: float) -> np.ndarray:
    """Keep connected marks that reach `high` somewhere and are at least `shortest` long."""
    labels, count = ndi.label(score > low, structure=np.ones((3, 3)))
    if count == 0:
        return np.zeros(score.shape, bool)
    index = np.arange(1, count + 1)
    peak = ndi.maximum(score, labels, index)
    extent = np.array([np.hypot(s[0].stop - s[0].start, s[1].stop - s[1].start) for s in ndi.find_objects(labels)])
    keep = np.concatenate([[False], (peak > high) & (extent >= shortest)])
    return keep[labels]
