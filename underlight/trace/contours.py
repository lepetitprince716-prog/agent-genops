from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from .ridge import LUMA, hysteresis, smoothstep, soften


def resize(picture: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    if picture.shape[:2] == shape:
        return picture
    planes = picture[..., None] if picture.ndim == 2 else picture
    size = (shape[1], shape[0])
    done = [np.asarray(Image.fromarray(planes[..., i]).resize(size, Image.Resampling.BICUBIC))
            for i in range(planes.shape[2])]
    return done[0] if picture.ndim == 2 else np.stack(done, axis=-1)


def working_shape(shape: tuple[int, ...], side: float) -> tuple[int, int]:
    factor = side / np.sqrt(shape[0] * shape[1])
    return max(16, round(shape[0] * factor)), max(16, round(shape[1] * factor))


def calm_surface(plane: np.ndarray, radius: int, softness: float) -> np.ndarray:
    """Edge-preserving smoothing with the picture as its own guide."""
    size = 2 * radius + 1
    mean = ndi.uniform_filter(plane, size)
    spread = np.maximum(ndi.uniform_filter(plane * plane, size) - mean * mean, 0)
    gain = spread / (spread + softness)
    return ndi.uniform_filter(gain, size) * plane + ndi.uniform_filter(mean * (1 - gain), size)


def flow(light: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    gy, gx = ndi.sobel(light, 0), ndi.sobel(light, 1)
    xx, yy, xy = (ndi.gaussian_filter(a, sigma) for a in (gx * gx, gy * gy, gx * gy))
    across = 0.5 * np.arctan2(2 * xy, xx - yy)
    return np.cos(across), -np.sin(across)


def follow(value: np.ndarray, dy: np.ndarray, dx: np.ndarray, sigma: float) -> np.ndarray:
    y0, x0 = np.mgrid[: value.shape[0], : value.shape[1]].astype(np.float32)
    total = value.copy()
    weight = 1.0
    for sign in (1, -1):
        y, x = y0, x0
        vy, vx = dy * sign, dx * sign
        for step in range(1, int(2 * sigma) + 1):
            y, x = y + vy, x + vx
            iy = np.clip(np.rint(y), 0, value.shape[0] - 1).astype(np.intp)
            ix = np.clip(np.rint(x), 0, value.shape[1] - 1).astype(np.intp)
            g = float(np.exp(-step * step / (2 * sigma * sigma)))
            total += g * ndi.map_coordinates(value, [y, x], order=1, mode="nearest")
            weight += g
            ny, nx = dy[iy, ix], dx[iy, ix]
            turn = np.where(ny * vy + nx * vx < 0, -1, 1)
            vy, vx = ny * turn, nx * turn
    return total / weight


def find_contours(rgb: np.ndarray, detail: float) -> np.ndarray:
    """Flow-guided difference of Gaussians on a smoothed working copy."""
    small = resize(rgb, working_shape(rgb.shape, 1100))
    # Lifted shadows, so that a wood against an evening sky has an outline too.
    light = (small @ LUMA).clip(0, 1) ** 0.6
    for _ in range(2):
        light = calm_surface(light, 3, 0.003)
    dy, dx = flow(light, 2.2)
    edge = np.zeros_like(light)
    for size in (0.8, 1.7, 3.4):
        wide = ndi.gaussian_filter(light, 1.8 * size)
        edge = np.maximum(edge, (wide - ndi.gaussian_filter(light, size)) / (wide + 0.15))
    edge = follow(edge, dy, dx, 3.5)
    level = 0.016 * 5 ** (0.5 - detail)
    return draw_crests(edge, dy, dx, 0.4 * level, level, 0.02, rgb.shape[:2])


def crisp(line: np.ndarray, low: float, high: float) -> np.ndarray:
    return np.clip((line - low) / (high - low), 0, 1).astype(np.float32)


def draw_crests(edge: np.ndarray, dy: np.ndarray, dx: np.ndarray, low: float, high: float,
                shortest: float, shape: tuple[int, int]) -> np.ndarray:
    """One even pen line along the crest of an edge map; (dy, dx) runs along the edges."""
    y, x = np.mgrid[: edge.shape[0], : edge.shape[1]].astype(np.float32)
    beside = [ndi.map_coordinates(edge, [y - s * dx, x + s * dy], order=1, mode="nearest") for s in (1, -1)]
    crest = edge * ((edge >= 0.985 * beside[0]) & (edge >= 0.985 * beside[1]))
    kept = hysteresis(crest, low, high, shortest * float(np.sqrt(edge.size)))
    pressure = 0.7 + 0.3 * smoothstep(edge, high, 3 * high)
    line = np.minimum(ndi.gaussian_filter((kept * pressure).astype(np.float32), 0.9) * 2.6, 1)
    return crisp(resize(line, shape), 0.25, 0.85)


def clean_contours(darkness: np.ndarray, shape: tuple[int, int], detail: float) -> np.ndarray:
    """Redraw the soft grey answer of a line network as solid strokes without crumbs."""
    dy, dx = flow(darkness, 1.5)
    edge = follow(soften(darkness, 0.6), dy, dx, 2.0)
    level = 0.22 * 3 ** (0.5 - detail)
    return draw_crests(edge, dy, dx, 0.35 * level, level, 0.02, shape)
