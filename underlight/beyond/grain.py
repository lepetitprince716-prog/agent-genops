"""Film grain and paper: a model smooths them away, so the new part gets what the old one has more of."""
from __future__ import annotations

import numpy as np

from ..circle.area import Box

_FINE, _COARSE = 1, 4
"""Finer than the first is grain. What changes over the second is drawn, and grain is not measured there."""
_CELL = 32
_TILE = 256
_LEAST = 0.6 / 255
"""Less than this nobody sees."""


def carried_on(picture: np.ndarray, new: np.ndarray, old: Box) -> np.ndarray:
    """The picture with the grain of its old part on the new one, in the strength that is missing there."""
    fine = picture - _smooth(picture, _FINE)
    drawn = np.abs(_smooth(picture, _FINE) - _smooth(picture, _COARSE)).max(2)
    there, here = _calm(fine, drawn, ~new), _calm(fine, drawn, new)
    if not len(there) or not len(here):
        return picture
    has, lacks = (np.median([fine[y : y + _CELL, x : x + _CELL].std() for y, x in cells]) for cells in (there, here))
    if has < _LEAST or lacks > 0.8 * has:
        return picture
    texture = _like(fine, there)
    height, width = new.shape
    laid = np.tile(texture, (-(-height // _TILE), -(-width // _TILE), 1))[:height, :width]
    return np.where(new[..., None], np.clip(picture + laid * np.sqrt(has**2 - lacks**2), 0, 1), picture)


def _calm(fine: np.ndarray, drawn: np.ndarray, where: np.ndarray) -> list[tuple[int, int]]:
    """The third of the cells in which least is drawn, clear of black and white."""
    height, width = (side // _CELL * _CELL for side in where.shape)
    cells = lambda values: values[:height, :width].reshape(height // _CELL, _CELL, width // _CELL, _CELL)
    whole = cells(where).all((1, 3))
    if not whole.any():
        return []
    quiet = np.where(whole, cells(drawn).mean((1, 3)), np.inf)
    return [(y * _CELL, x * _CELL) for y, x in zip(*np.nonzero(quiet <= np.quantile(quiet[whole], 1 / 3)))]


def _like(fine: np.ndarray, cells: list[tuple[int, int]]) -> np.ndarray:
    """A tile with the same coarseness and colour of grain, and no picture in it: every wave keeps its strength and gets a place by chance."""
    pieces = np.stack([fine[y : y + _CELL, x : x + _CELL] for y, x in cells[:: max(1, len(cells) // 64)]])
    window = np.outer(np.hanning(_CELL), np.hanning(_CELL))[None, ..., None]
    strength = np.sqrt((np.abs(np.fft.fft2(pieces * window, axes=(1, 2))) ** 2).mean(0))
    point = np.zeros((_CELL, _CELL, 1), np.float32)
    point[_CELL // 2, _CELL // 2] = 1
    kept = np.abs(np.fft.fft2(point - _smooth(point, _FINE), axes=(0, 1)))
    strength = strength / np.maximum(kept, 0.35)
    kernel = np.fft.fftshift(np.fft.ifft2(strength, axes=(0, 1)).real, axes=(0, 1))
    spread = np.zeros((_TILE, _TILE, 3))
    spread[:_CELL, :_CELL] = kernel
    chance = np.fft.fft2(np.random.default_rng(0).standard_normal((_TILE, _TILE)))[..., None]
    tile = np.fft.ifft2(np.fft.fft2(spread, axes=(0, 1)) * chance, axes=(0, 1)).real
    return (tile / (tile - _smooth(tile, _FINE)).std()).astype(np.float32)


def _smooth(picture: np.ndarray, reach: int) -> np.ndarray:
    """The mean of the neighbourhood, twice."""
    for axis in (0, 1, 0, 1):
        size = 2 * reach + 1
        edges = [(0, 0)] * picture.ndim
        edges[axis] = (reach + 1, reach)
        sums = np.cumsum(np.pad(picture.astype(np.float64), edges, mode="edge"), axis)
        picture = ((np.take(sums, range(size, sums.shape[axis]), axis) - np.take(sums, range(sums.shape[axis] - size), axis)) / size).astype(np.float32)
    return picture
