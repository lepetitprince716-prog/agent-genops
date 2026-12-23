"""Layers that give the picture they came from, byte for byte, when they are put together again."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

_ROWS = 512
_NEAR = 0.3
_TRIES = 9


@dataclass(frozen=True)
class Sheet:
    """One layer as large as the picture: straight colours and cover, 8 bits each."""

    name: str
    pixels: np.ndarray

    @property
    def cover(self) -> np.ndarray:
        return self.pixels[..., 3]


def exact(picture: np.ndarray, ground: np.ndarray, layers: Sequence[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, list[np.ndarray]]:
    """The ground and the layers as bytes, from the back to the front, so that together they are `picture`.

    `layers` are colours and cover, as they should be. Colours and cover give way by as little as rounding asks for, and only
    in the layer that lies on top at that place. Where a cover is too thin to reach the picture's colour at all, it becomes thicker.
    """
    height, width = picture.shape[:2]
    base = _bytes(ground)
    made = [np.zeros((height, width, 4), np.uint8) for _ in layers]
    covers = [_bytes(cover) for _, cover in layers]
    above = [np.zeros((height, width), bool) for _ in layers]
    for number in range(len(layers) - 2, -1, -1):
        above[number] = above[number + 1] | (covers[number + 1] > 0)
    bare = ~np.any([cover > 0 for cover in covers], 0) if covers else np.ones((height, width), bool)
    base[bare] = picture[bare]
    for top in range(0, height, _ROWS):
        rows = slice(top, top + _ROWS)
        wanted, under = picture[rows].astype(np.float64), base[rows].astype(np.float64)
        for (colours, _), cover, higher, pixels in zip(layers, covers, above, made):
            alpha = cover[rows].astype(np.float64) / 255
            mine = (alpha > 0) & ~higher[rows]
            ink = np.rint(np.clip(colours[rows], 0, 1) * 255.0)
            if mine.any():
                want, below, thick = wanted[mine], under[mine], alpha[mine]
                needs = np.where(want > below, (want - below) / np.maximum(255 - below, 1e-9), (below - want) / np.maximum(below, 1e-9)).max(-1)
                thick = np.maximum(thick, np.ceil(np.minimum(needs, 1) * 255 - 1e-9) / 255)
                alpha[mine], ink[mine] = met(want, below, thick)
            pixels[rows, :, :3] = ink
            pixels[rows, :, 3] = np.rint(alpha * 255)
            under = under + (ink - under) * alpha[..., None]
    return base, made


def met(want: np.ndarray, below: np.ndarray, cover: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cover and colours that bring `below` to `want`. Where rounding leaves it nearly half a step away, a slightly thicker cover meets it better,
    so that a program that reckons with less care comes to the same bytes."""
    best, ink = cover.copy(), np.rint(np.clip((want - (1 - cover[:, None]) * below) / cover[:, None], 0, 255))
    off = np.abs(below + (ink - below) * best[:, None] - want).max(-1)
    for step in range(1, _TRIES):
        some = np.flatnonzero(off > _NEAR)
        if not len(some):
            break
        thicker = np.minimum(cover[some] + step / 255, 1)[:, None]
        there = np.rint(np.clip((want[some] - (1 - thicker) * below[some]) / thicker, 0, 255))
        its = np.abs(below[some] + (there - below[some]) * thicker - want[some]).max(-1)
        better = its < off[some]
        best[some[better]], ink[some[better]], off[some[better]] = thicker[better, 0], there[better], its[better]
    return best, ink


def see_through(picture: np.ndarray, clear: np.ndarray, layers: Sequence[np.ndarray]) -> list[np.ndarray]:
    """A picture with see-through places: each such pixel lies on one layer alone, as it was, or it would become more solid with every layer above it.

    `layers` are RGBA from the back to the front, the ground first.
    """
    result = [pixels.copy() for pixels in layers]
    open_ = clear < 255
    for pixels in reversed(result):
        its = open_ & ((pixels[..., 3] > 127) | (pixels is result[0]))
        for other in result:
            other[its] = 0
        pixels[its] = np.concatenate([picture[its], clear[its][:, None]], 1)
        open_ &= ~its
    return result


def together(base: np.ndarray, layers: Sequence[np.ndarray]) -> np.ndarray:
    """What anybody sees who lays the layers on each other."""
    under = base.astype(np.float64)
    for pixels in layers:
        under += (pixels[..., :3] - under) * (pixels[..., 3:] / 255.0)
    return np.rint(under).astype(np.uint8)


def _bytes(shares: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(shares, 0, 1) * 255).astype(np.uint8)
