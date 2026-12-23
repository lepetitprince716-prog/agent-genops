"""What a model drew as a line drawing, as ink on nothing: no paper, no wash, no frame, and lines that hold when they are printed large."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

LUMA = np.array([0.299, 0.587, 0.114], np.float32)
WIDEST_LINE = 14
"""In pixels of a picture with one megapixel. Whatever is wider and black is a shape."""
STROKE = 3
"""How wide a thin line is, to know how dark it is in its middle."""
NOISE = 0.03
"""Paper and its grain are lighter than this."""
SMALLEST_OPENED = 1200
"""A black shape smaller than this, an eye or a button, stays black in every hand."""
LARGER = 2
"""A model draws a line of two or three pixels. Twice as large it prints, and its edge is as sharp."""
KEEPS_GREY = {"pencil"}
"""A faint line stays faint."""
OPEN = {"even", "one"}
"""Hands that fill nothing: a black shape becomes its own outline."""


def line_drawing(picture: np.ndarray, hand: str) -> np.ndarray:
    """How much ink lies on every pixel, 0 to 1, `LARGER` times the size of the picture."""
    light = np.clip(np.asarray(picture, np.float32) @ LUMA, 0, 1)
    unit = float(np.sqrt(light.size)) / 1024
    light = light / max(float(np.percentile(light, 90)), 0.2)
    around = _without_lines(light, unit)
    cover = np.clip(1 - light / np.maximum(around, 0.05), 0, 1)
    solid = _solid(light, unit)
    if hand in OPEN:
        solid = _large(solid, SMALLEST_OPENED * unit * unit)
        cover = np.maximum(cover * (ndi.distance_transform_edt(solid) < 2.5 * unit), _rim(solid, unit))
    else:
        cover = np.where(solid, np.maximum(cover, 1 - light), cover)
    large = _enlarged(cover)
    dark = ndi.maximum_filter(large, size=2 * round(STROKE * unit * LARGER / 2) + 1)
    usual = _usual(large, dark)
    grain = 3 * float(np.median(cover))
    least = max(float(np.clip(0.3 * usual, NOISE, 2 * NOISE)), grain)
    edge = _between(large / np.maximum(dark, least), 0.35, 0.65)
    pressed = np.clip(dark / usual, 0.25, 1) if hand in KEEPS_GREY else 1
    sharp = edge * _between(dark, least, 2 * least) * pressed
    return _without_dust(sharp, unit * LARGER).astype(np.float32)


def _without_lines(light: np.ndarray, unit: float) -> np.ndarray:
    """The paper and every wash on it. Whatever is narrower than the widest pen is closed over."""
    wide = 2 * max(3, round(WIDEST_LINE / 2 * unit)) + 1
    return ndi.gaussian_filter(ndi.grey_closing(light, size=(wide, wide)), 2 * unit)


def _solid(light: np.ndarray, unit: float) -> np.ndarray:
    """Shapes filled with black. The lines that run into one are no part of it."""
    black = light < 0.3
    wide = WIDEST_LINE / 2 * unit
    core = ndi.distance_transform_edt(black) > wide
    return black & (ndi.distance_transform_edt(~core) <= wide + 1) if core.any() else core


def _large(shapes: np.ndarray, area: float) -> np.ndarray:
    labels, count = ndi.label(shapes)
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    sizes[0] = 0
    return (sizes >= area)[labels]


def _rim(solid: np.ndarray, unit: float) -> np.ndarray:
    if not solid.any():
        return np.zeros(solid.shape, np.float32)
    inside = ndi.gaussian_filter((ndi.distance_transform_edt(solid) - ndi.distance_transform_edt(~solid)).astype(np.float32), 1.5 * unit)
    return np.clip(inside + 0.5, 0, 1) * np.clip(2.5 * unit + 0.5 - inside, 0, 1)


def _enlarged(cover: np.ndarray) -> np.ndarray:
    height, width = cover.shape
    return np.asarray(Image.fromarray(cover).resize((width * LARGER, height * LARGER), Image.Resampling.BICUBIC), np.float32)


def _usual(cover: np.ndarray, dark: np.ndarray) -> float:
    """How dark the lines of this drawing are along their middle, faint ones and heavy ones together."""
    middle = dark[(cover == dark) & (cover > 1.5 * NOISE)]
    return max(float(np.percentile(middle, 75)), 3 * NOISE) if middle.size else 1.0


def _between(cover: np.ndarray, low: float, high: float) -> np.ndarray:
    share = np.clip((cover - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)


def _without_dust(cover: np.ndarray, unit: float) -> np.ndarray:
    """Specks that are no dot of a pen."""
    labels, count = ndi.label(cover > 0.15, structure=np.ones((3, 3)))
    if not count:
        return cover
    ink = ndi.sum(cover, labels, np.arange(count + 1))
    ink[0] = np.inf
    return np.where(ink[labels] < 5 * unit * unit, 0, np.where(labels > 0, cover, 0))
