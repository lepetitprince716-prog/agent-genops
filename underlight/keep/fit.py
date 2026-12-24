from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import fft
from scipy.ndimage import affine_transform, gaussian_filter, spline_filter

from .pixels import as_picture, resize, within

TRUST = 0.45
SEARCH_SIDE = 384
SEARCH_SHIFT = 0.08
SEARCH_SCALES = (-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.03)
REFINE_SIDES = (384, 768, 1536)


@dataclass(frozen=True)
class Fit:
    """Where the original's content sits in the moved picture.

    A point at offset p from the original's centre is found at scale * p + (dx, dy)
    from the moved picture's centre, in pixels of the original. score runs from
    0 (no common edges) to 1 (the same edges everywhere).
    """

    dx: float
    dy: float
    scale: float
    score: float

    @property
    def trusted(self) -> bool:
        return self.score >= TRUST


def _edges(picture: np.ndarray) -> np.ndarray:
    energy = np.zeros(picture.shape[:2], np.float32)
    for channel in range(picture.shape[2]):
        smooth = gaussian_filter(picture[..., channel], 0.8, mode="nearest")
        down, across = np.gradient(smooth)
        energy += down * down + across * across
    strength = np.sqrt(energy)
    around = gaussian_filter(strength, max(picture.shape[:2]) / 30.0, mode="nearest")
    return np.tanh(0.5 * strength / (around + 0.004))


def _standard(plane: np.ndarray) -> np.ndarray:
    centred = plane - plane.mean()
    return centred / (centred.std() + 1e-6)


def _sample(coefficients: np.ndarray, size: tuple[int, int], down: float, across: float, scale: float,
            order: int = 3) -> np.ndarray:
    rows, columns = size
    ratio_y, ratio_x = coefficients.shape[0] / rows, coefficients.shape[1] / columns
    step = (scale * ratio_y, scale * ratio_x)
    start = (
        (coefficients.shape[0] - 1) / 2 + (down - scale * (rows - 1) / 2) * ratio_y,
        (coefficients.shape[1] - 1) / 2 + (across - scale * (columns - 1) / 2) * ratio_x,
    )
    return affine_transform(coefficients, step, start, output_shape=size, order=order, mode="nearest", prefilter=False)


def _search(original: np.ndarray, moved: np.ndarray) -> tuple[float, float, float]:
    size = original.shape
    window = np.hanning(size[0])[:, None] * np.hanning(size[1])[None, :]
    shape = tuple(fft.next_fast_len(2 * n, real=True) for n in size)
    fixed = np.conj(fft.rfft2(_standard(original) * window, shape))
    reach_y, reach_x = (max(2, round(SEARCH_SHIFT * n)) for n in size)
    best = (-np.inf, 0.0, 0.0, 1.0)
    for change in SEARCH_SCALES:
        candidate = _sample(moved, size, 0.0, 0.0, 1.0 + change, order=1)
        surface = fft.irfft2(fft.rfft2(_standard(candidate) * window, shape) * fixed, shape)
        near = np.roll(surface, (reach_y, reach_x), (0, 1))[: 2 * reach_y + 1, : 2 * reach_x + 1]
        row, column = np.unravel_index(int(near.argmax()), near.shape)
        if near[row, column] > best[0]:
            best = (float(near[row, column]), (row - reach_y) * (1 + change), (column - reach_x) * (1 + change), 1 + change)
    return best[1], best[2], best[3]


def _refine(original: np.ndarray, moved: np.ndarray, start: tuple[float, float, float], blur: float,
            steps: int) -> tuple[float, float, float]:
    rows, columns = original.shape
    y = (np.arange(rows, dtype=np.float32) - (rows - 1) / 2)[:, None]
    x = (np.arange(columns, dtype=np.float32) - (columns - 1) / 2)[None, :]
    half = max(rows, columns) / 2
    target = _standard(gaussian_filter(original, blur, mode="nearest"))
    coefficients = spline_filter(gaussian_filter(moved, blur, mode="nearest"), order=3, output=np.float32, mode="nearest")
    down, across, scale = start
    margin = max(3, round(0.02 * max(rows, columns)))
    inner = tuple(np.s_[edge:-edge] for edge in (min(margin, side // 4) for side in (rows, columns)))
    for _ in range(steps):
        current = _standard(_sample(coefficients, (rows, columns), down, across, scale))
        slope_y, slope_x = np.gradient(current)
        basis = np.stack([slope_y[inner], slope_x[inner], ((slope_y * y + slope_x * x) / half)[inner],
                          current[inner], np.ones_like(current[inner])]).reshape(5, -1)
        error = (target - current)[inner].ravel()
        spread = 4.0 * np.median(np.abs(error)) + 0.1
        weighted = basis / (1.0 + (error / spread) ** 2)
        normal = weighted @ basis.T
        normal[np.diag_indices(5)] += 1e-4 * error.size
        move = np.linalg.solve(normal, weighted @ error)
        limit = 0.02 * max(rows, columns)
        move = np.clip(move, -limit, limit)
        down, across, scale = down + float(move[0]), across + float(move[1]), scale + float(move[2]) / half
        if np.abs(move[:3]).max() < 0.004:
            break
    return down, across, scale


def _agreement(original: np.ndarray, moved: np.ndarray, found: tuple[float, float, float]) -> float:
    blur = max(1.0, max(original.shape) / 900.0)
    first = gaussian_filter(original, blur, mode="nearest")
    second = _sample(gaussian_filter(moved, blur, mode="nearest"), original.shape, *found, order=1)
    if first.std() < 0.01 or second.std() < 0.01:
        return 0.0
    return float(np.clip((_standard(first) * _standard(second)).mean(), 0.0, 1.0))


def align(original: np.ndarray, moved: np.ndarray) -> Fit:
    original = as_picture(original, "original")
    moved = as_picture(moved, "moved")
    longest = max(original.shape[:2])
    found = (0.0, 0.0, 1.0)
    previous: tuple[int, int] | None = None
    for side in REFINE_SIDES:
        size = within(original.shape, side)
        if size == previous:
            break
        fixed, loose = _edges(resize(original, size)), _edges(resize(moved, size))
        if previous is None:
            found = _search(fixed, loose)
            found = _refine(fixed, loose, found, 4.0, 12)
        else:
            found = (found[0] * size[0] / previous[0], found[1] * size[1] / previous[1], found[2])
        found = _refine(fixed, loose, found, 3.0, 20)
        previous = size
        if side >= longest:
            break
    score = _agreement(fixed, loose, found)
    if score == 0.0:
        return Fit(0.0, 0.0, 1.0, 0.0)
    across, down = found[1] * original.shape[1] / size[1], found[0] * original.shape[0] / size[0]
    return Fit(float(across), float(down), float(found[2]), score)


def settle(moved: np.ndarray, fit: Fit, size: tuple[int, int]) -> np.ndarray:
    """Resample moved onto the original's grid; size is (height, width)."""
    moved = as_picture(moved, "moved")
    if moved.shape[:2] == tuple(size) and (fit.dx, fit.dy, fit.scale) == (0.0, 0.0, 1.0):
        return moved
    shrink = [max(1.0, fit.scale * have / want) for have, want in zip(moved.shape[:2], size)]
    if max(shrink) > 1.1:
        moved = gaussian_filter(moved, [0.45 * np.sqrt(s * s - 1) for s in shrink] + [0], mode="nearest")
    layers = [
        _sample(spline_filter(moved[..., c], order=3, output=np.float32, mode="nearest"), tuple(size), fit.dy, fit.dx, fit.scale)
        for c in range(3)
    ]
    return np.clip(np.stack(layers, axis=-1), 0.0, 1.0)
