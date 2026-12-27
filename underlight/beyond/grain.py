"""Film grain and paper: a model smooths them away, so the new part gets what the old one has more of."""
from __future__ import annotations

import numpy as np

_FINE, _COARSE = 1, 4
"""Finer than the first is grain. What changes over the second is drawn, and grain is not measured there."""
_CELL = 32
_MOST_CELLS = 600
_TILE = 256
_LEAST = 0.6 / 255
"""Less than this nobody sees."""


def carried_on(picture: np.ndarray, new: np.ndarray) -> np.ndarray:
    """The picture with the grain of its old part on the `new` one, in the strength that is missing there."""
    there, here = _calm(picture, ~new), _calm(picture, new)
    if not len(there) or not len(here):
        return picture
    has, lacks = (float(np.median(cells.std((1, 2, 3)))) for cells in (there, here))
    if has < _LEAST or lacks > 0.8 * has:
        return picture
    height, width = new.shape
    laid = np.tile(_like(there) * (has**2 - lacks**2) ** 0.5, (-(-height // _TILE), -(-width // _TILE), 1))[:height, :width]
    return np.where(new[..., None], np.clip(picture + laid, 0, 1), picture)


def _calm(picture: np.ndarray, where: np.ndarray) -> np.ndarray:
    """What is finer than drawing, in the third of the cells where least is drawn. A large picture is asked in many places, not everywhere."""
    side = _CELL + 2 * _COARSE * 2
    places = [(y, x) for y in range(0, where.shape[0] - side + 1, _CELL) for x in range(0, where.shape[1] - side + 1, _CELL) if where[y, x] and where[y + side - 1, x + side - 1] and where[y : y + side, x : x + side].all()]
    if not places:
        return np.empty((0, _CELL, _CELL, 3))
    places = [places[round(at)] for at in np.linspace(0, len(places) - 1, min(len(places), _MOST_CELLS))]
    seen = np.stack([picture[y : y + side, x : x + side] for y, x in places])
    fine, coarse = _smooth(seen, _FINE), _smooth(seen, _COARSE)
    inside = (slice(None), *(slice(2 * _COARSE, 2 * _COARSE + _CELL),) * 2)
    drawn = np.abs(fine - coarse)[inside].mean((1, 2, 3))
    return (seen - fine)[inside][drawn <= np.quantile(drawn, 1 / 3)]


def _like(cells: np.ndarray) -> np.ndarray:
    """A tile with the same coarseness and colour of grain, and no picture in it: every wave keeps its strength and gets a place by chance."""
    window = np.outer(np.hanning(_CELL), np.hanning(_CELL))[None, ..., None]
    strength = np.sqrt((np.abs(np.fft.fft2(cells * window, axes=(1, 2))) ** 2).mean(0))
    point = np.zeros((1, _CELL, _CELL, 1), np.float32)
    point[0, _CELL // 2, _CELL // 2] = 1
    kept = np.abs(np.fft.fft2(point - _smooth(point, _FINE), axes=(1, 2)))[0]
    kernel = np.fft.fftshift(np.fft.ifft2(strength / np.maximum(kept, 0.35), axes=(0, 1)).real, axes=(0, 1))
    spread = np.zeros((_TILE, _TILE, 3))
    spread[:_CELL, :_CELL] = kernel
    chance = np.fft.fft2(np.random.default_rng(0).standard_normal((_TILE, _TILE)))[..., None]
    tile = np.fft.ifft2(np.fft.fft2(spread, axes=(0, 1)) * chance, axes=(0, 1)).real[None]
    return (tile / (tile - _smooth(tile, _FINE)).std())[0].astype(np.float32)


def _smooth(cells: np.ndarray, reach: int) -> np.ndarray:
    """The mean of the neighbourhood, twice."""
    size = 2 * reach + 1
    for axis in (1, 2, 1, 2):
        edges = [(0, 0)] * 4
        edges[axis] = (reach + 1, reach)
        sums = np.cumsum(np.pad(cells, edges, mode="edge"), axis, np.float64)
        ends, starts = [slice(None)] * 4, [slice(None)] * 4
        ends[axis], starts[axis] = slice(size, None), slice(None, -size)
        cells = ((sums[tuple(ends)] - sums[tuple(starts)]) / size).astype(np.float32)
    return cells
