from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi

from .ridge import Scale


def disc(radius: int) -> np.ndarray:
    y, x = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    return x * x + y * y <= radius * radius + 0.5


def blockwise(plane: np.ndarray, block: int, percentile: float) -> np.ndarray:
    h, w = plane.shape
    padded = np.pad(plane, ((0, -h % block), (0, -w % block)), mode="reflect" if min(h, w) > block else "edge")
    rows, cols = padded.shape[0] // block, padded.shape[1] // block
    cells = padded.reshape(rows, block, cols, block).transpose(0, 2, 1, 3).reshape(rows, cols, -1)
    return np.percentile(cells, percentile, axis=2).astype(np.float32)


def spread_out(cells: np.ndarray, block: int, shape: tuple[int, int]) -> np.ndarray:
    y = (np.arange(shape[0]) + 0.5) / block - 0.5
    x = (np.arange(shape[1]) + 0.5) / block - 0.5
    rows = ndi.map_coordinates(cells, np.meshgrid(y, np.arange(cells.shape[1]), indexing="ij"), order=1, mode="nearest")
    return ndi.map_coordinates(rows, np.meshgrid(np.arange(shape[0]), x, indexing="ij"), order=1, mode="nearest")


def paper_colour(rgb: np.ndarray) -> np.ndarray:
    pixels = rgb[::4, ::4].reshape(-1, 3)
    brightness = pixels.max(1)
    bright = pixels[brightness >= np.percentile(brightness, 60)]
    ratio = bright / np.maximum(bright.max(1, keepdims=True), 1e-3)
    least = ratio.min(1)
    plain = ratio[least >= np.percentile(least, 50)]
    return np.median(plain, axis=0).astype(np.float32)


def paper_light(rgb: np.ndarray, tint: np.ndarray) -> np.ndarray:
    """Brightness of the bare sheet everywhere, including under the marks."""
    scale = Scale.of(rgb.shape)
    block = scale.px(8, 3)
    brightness = (rgb / tint).max(2)
    cells = blockwise(brightness, block, 80)
    reach = max(2, round(0.05 * float(np.sqrt(cells.size))))
    pad = 2 * reach
    padded = np.pad(cells, pad, mode="edge")
    closed = ndi.grey_closing(padded, footprint=disc(reach))
    # The median keeps small specks of glare from lifting the paper level.
    closed = ndi.gaussian_filter(np.minimum(closed, ndi.median_filter(closed, 5) + 0.02), 1.0)[pad:-pad, pad:-pad]
    # Under a large black shape no paper shows at all. No shadow takes more than two thirds of the light.
    return np.maximum(spread_out(closed, block, rgb.shape[:2]), max(0.05, 0.33 * float(np.percentile(closed, 75))))


def lift_marks(rgb: np.ndarray, black: float, white: float) -> np.ndarray:
    tint = paper_colour(rgb)
    flat = rgb / (tint * paper_light(rgb, tint)[..., None])
    flat = np.clip(flat, 0, 1).astype(np.float32)
    darkest = flat.min(2)
    alpha = np.clip((white - darkest) / (white - black), 0, 1)
    veil = 1 - np.maximum(alpha, 1 - darkest)
    colour = np.clip((flat - veil[..., None]) / np.maximum(1 - veil, 1e-3)[..., None], 0, 1)

    trust = np.square(alpha) + 1e-5
    sigma = 1.2 * Scale.of(rgb.shape).unit
    total = ndi.gaussian_filter(trust, sigma)
    settled = np.stack([ndi.gaussian_filter(colour[..., i] * trust, sigma) / total for i in range(3)], axis=-1)
    own = np.clip(alpha * 2.5, 0, 1)[..., None]
    colour = colour * own + settled * (1 - own)
    return np.concatenate([colour, alpha[..., None]], axis=2).astype(np.float32)
