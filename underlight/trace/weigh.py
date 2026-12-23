"""Thicker and thinner lines out of the ones that are there: each stroke swells and narrows where it did before."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi

REACH = 3.0
"""At either end of the ruler a line is so many times as wide, or as thin, as it was drawn."""
THINNEST = 0.6
_AT_MOST = 3.0
"""A black shape is no pen stroke. It grows and shrinks by no more than a line of so many usual widths."""

_EVEN = 2.5
"""A width is felt along the stroke, not from one pixel to the next."""


@dataclass(frozen=True)
class Strokes:
    """What a change of weight needs, for every pixel: how far it lies inside the edge of its line (negative outside), half the width of that line, and how dark the line is."""

    inside: np.ndarray
    half: np.ndarray
    dark: np.ndarray

    def drawn(self, weight: float) -> np.ndarray:
        wide = self.half * REACH ** (2 * weight - 1)
        return (np.clip(0.5 + self.inside + np.maximum(wide, np.minimum(self.half, THINNEST)) - self.half, 0, 1) * self.dark).astype(np.float32)


def strokes(cover: np.ndarray) -> Strokes:
    from ..keep.thinning import centreline

    dark = ndi.grey_dilation(cover, size=(5, 5))
    share = cover / np.maximum(dark, 1e-3)
    line = (share > 0.5) & (dark > 0.06)
    if not line.any():
        return Strokes(np.full(cover.shape, -99, np.float32), np.ones(cover.shape, np.float32), np.zeros(cover.shape, np.float32))
    within, (row, column) = ndi.distance_transform_edt(~line, return_indices=True)
    inside = np.where(line, ndi.distance_transform_edt(line) - 0.5, 0.5 - within)
    inside = np.where((inside < 0.9) & (inside > -0.9), np.clip(share - 0.5, -0.9, 0.9), inside)
    middle = centreline(np.pad(line, 1))[1:-1, 1:-1]
    middle |= line & (ndi.distance_transform_edt(line) == ndi.maximum_filter(ndi.distance_transform_edt(line), 3)) & ~ndi.binary_dilation(middle, iterations=3)
    near = ndi.distance_transform_edt(~middle, return_distances=False, return_indices=True)
    half = np.maximum(inside[near[0], near[1]], 0.5)
    half = np.minimum(half, _AT_MOST * float(np.median(half[middle])))
    half = ndi.gaussian_filter(np.where(line, half, 0).astype(np.float32), _EVEN) / np.maximum(ndi.gaussian_filter(line.astype(np.float32), _EVEN), 1e-3)
    return Strokes(inside.astype(np.float32), half[row, column].astype(np.float32), dark[row, column].astype(np.float32))


def weigh(cover: np.ndarray, weight: float) -> np.ndarray:
    """0.5 leaves every pixel as it is."""
    return cover if weight == 0.5 else strokes(cover).drawn(weight)
