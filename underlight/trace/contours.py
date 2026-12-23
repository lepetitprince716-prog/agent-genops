from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from .ridge import LUMA, Scale, hysteresis, smoothstep, soften
from .strokes import recover_strokes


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


def flow(planes: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    """The direction along the edges of one plane, or of several together."""
    planes = planes.reshape(-1, *planes.shape[-2:])
    gy, gx = ndi.sobel(planes, 1), ndi.sobel(planes, 2)
    xx, yy, xy = (ndi.gaussian_filter(a.sum(0), sigma) for a in (gx * gx, gy * gy, gx * gy))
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
    """Outlines where the light or the colour changes, and inside them the dark strokes that make a face."""
    small = resize(rgb, working_shape(rgb.shape, 1100))
    # Lifted shadows, so that a wood against an evening sky has an outline too.
    light, colour = (small @ LUMA).clip(0, 1) ** 0.6, _colourfulness(small)
    for _ in range(2):
        light, colour = calm_surface(light, 3, 0.003), calm_surface(colour, 3, 0.005)
    dy, dx = flow(np.stack([light, colour]), 2.2)
    by_light, by_colour = np.zeros_like(light), np.zeros_like(light)
    for size in (0.8, 1.7, 3.4):
        wide = ndi.gaussian_filter(light, 1.8 * size)
        by_light = np.maximum(by_light, (wide - ndi.gaussian_filter(light, size)) / (wide + 0.15))
        step = ndi.gaussian_filter(colour, size) - ndi.gaussian_filter(colour, 1.8 * size)
        by_colour = np.maximum(by_colour, step / (wide + 0.15))
    by_light, by_colour = follow(by_light, dy, dx, 3.5), follow(by_colour, dy, dx, 3.5)
    clear = 0.016 * 5 ** (0.5 - detail)
    level = np.quantile(np.maximum(by_light, by_colour), 1 - 0.1 * 3 ** (detail - 0.5)).clip(0.6 * clear, clear)
    # Light draws an edge on its dark side and colour on its colourful side: both at once would be two lines.
    alone = ndi.maximum_filter(by_light, 23) < 0.9 * level
    edge = np.maximum(by_light, np.where(alone, by_colour, 0))
    outlines = draw_crests(edge, dy, dx, 0.4 * level, level, 0.02, rgb.shape[:2])
    return np.maximum(outlines, _strokes_between(outlines, rgb, detail))


def _colourfulness(rgb: np.ndarray) -> np.ndarray:
    red, green, blue = np.moveaxis(rgb, -1, 0)
    return np.hypot(red - green, (red + green) / 2 - blue)


def _strokes_between(outlines: np.ndarray, rgb: np.ndarray, detail: float) -> np.ndarray:
    """Eyes, a mouth, folds: dark strokes away from every outline."""
    unit = Scale.of(rgb.shape).unit
    strokes = crisp(recover_strokes(rgb, detail), 0.15, 0.7)
    away = ndi.distance_transform_edt(outlines < 0.4) > 3.5 * unit
    kept = hysteresis(np.where(away, strokes, 0), 0.2, 0.6, 8 * unit)
    return strokes * ndi.maximum_filter(kept, 3)


def share_on_strokes(rgb: np.ndarray) -> float:
    """How much more often edges run along dark strokes than chance would have it, and a little for strokes that are bold."""
    small = resize(rgb, working_shape(rgb.shape, 700)).clip(0, 1)
    strokes = recover_strokes(small, 0.5)
    steep = ndi.gaussian_gradient_magnitude(small @ LUMA, 1.2)
    edges = steep > max(0.03, float(np.quantile(steep, 0.93)))
    near = ndi.binary_dilation(strokes > 0.4, iterations=3)
    if not edges.any() or near.all():
        return 0.0
    return float((near[edges].mean() - near.mean()) / (1 - near.mean()) + 2 * (strokes > 0.7).mean())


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
