from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import gaussian_filter

WIDTHS = (1.1, 2.2, 4.0)


@dataclass(frozen=True)
class Traces:
    """Centre pixels of dark strokes or of colour borders, with contrast, direction in radians and half width."""

    where: np.ndarray
    contrast: np.ndarray
    angle: np.ndarray
    half_width: np.ndarray


def dark_strokes(luma: np.ndarray, scale: float, faintest: float) -> Traces:
    contrast = np.zeros(luma.shape, np.float32)
    angle = np.zeros(luma.shape, np.float32)
    where = np.zeros(luma.shape, bool)
    half_width = np.zeros(luma.shape, np.float32)
    for width in WIDTHS:
        sigma = max(0.9, width * scale)
        ddy = gaussian_filter(luma, sigma, order=(2, 0), mode="nearest")
        ddx = gaussian_filter(luma, sigma, order=(0, 2), mode="nearest")
        dxy = gaussian_filter(luma, sigma, order=(1, 1), mode="nearest")
        dy = gaussian_filter(luma, sigma, order=(1, 0), mode="nearest")
        dx = gaussian_filter(luma, sigma, order=(0, 1), mode="nearest")
        spread = np.hypot((ddx - ddy) / 2, dxy)
        bend = (ddx + ddy) / 2 + spread
        other = (ddx + ddy) / 2 - spread
        normal = 0.5 * np.arctan2(2 * dxy, ddx - ddy)
        slope = dx * np.cos(normal) + dy * np.sin(normal)
        depth = 2.0 * sigma * sigma * bend
        centred = np.abs(slope) <= 0.75 * np.maximum(bend, 1e-9)
        lineal = np.abs(other) < 0.6 * bend
        found = centred & lineal & (depth > np.maximum(contrast * 1.15, faintest))
        better = found
        contrast[better] = depth[better]
        angle[better] = normal[better]
        half_width[better] = np.sqrt(3) * sigma
        where |= better
    return Traces(where, contrast, angle, half_width)


def borders(picture: np.ndarray, scale: float, faintest: float) -> Traces:
    sigma = max(0.9, 1.2 * scale)
    best = np.zeros(picture.shape[:2], np.float32)
    dy = np.zeros_like(best)
    dx = np.zeros_like(best)
    for channel in range(picture.shape[2]):
        down = gaussian_filter(picture[..., channel], sigma, order=(1, 0), mode="nearest")
        across = gaussian_filter(picture[..., channel], sigma, order=(0, 1), mode="nearest")
        size = np.hypot(down, across)
        larger = size > best
        best[larger], dy[larger], dx[larger] = size[larger], down[larger], across[larger]
    angle = np.arctan2(dy, dx)
    step = np.round(angle / (np.pi / 4)).astype(int) % 4
    padded = np.pad(best, 1)
    peak = np.zeros(best.shape, bool)
    for index, (row, column) in enumerate(((0, 1), (1, 1), (1, 0), (1, -1))):
        ahead = padded[1 + row : padded.shape[0] - 1 + row, 1 + column : padded.shape[1] - 1 + column]
        behind = padded[1 - row : padded.shape[0] - 1 - row, 1 - column : padded.shape[1] - 1 - column]
        peak |= (step == index) & (best >= ahead) & (best > behind)
    contrast = best * sigma * np.sqrt(2 * np.pi)
    return Traces(peak & (contrast > faintest), contrast, angle.astype(np.float32), np.zeros_like(contrast))
