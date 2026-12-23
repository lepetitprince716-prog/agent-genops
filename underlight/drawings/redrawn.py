"""What a model drew after a picture, as ink in the size and at the place of that picture."""
from __future__ import annotations

import numpy as np
from PIL import Image

from ..keep import Fit, align, settle
from ..trace import line_drawing

GRID = 16
FARTHEST = 0.03
"""A model shifts a picture by a few pixels. A match farther off than this share of a side is a wrong one."""

MEGAPIXELS = 1.0
"""Smaller or larger, the model begins to fill dark things with black."""

WORDS = "Turn this picture into a colouring page: thin even black outlines on pure white, every shape closed. Same composition, nothing added, nothing left out."
FEW = " Draw only the few large outlines and leave out every small thing, texture, wrinkle and pattern."
MANY = " Draw every small thing too: strands of hair, folds, wrinkles, leaves, bricks, patterns and textures."


def asked(detail: float) -> str:
    """What the model is told. It hears three steps, not every number between them."""
    return WORDS + (FEW if detail < 0.35 else MANY if detail > 0.65 else "")


def model_size(width: int, height: int) -> tuple[int, int]:
    share = (MEGAPIXELS * 1024 * 1024 / (width * height)) ** 0.5
    return max(GRID, round(width * share / GRID) * GRID), max(GRID, round(height * share / GRID) * GRID)


def ink_over(picture: np.ndarray, drawn: np.ndarray) -> np.ndarray:
    """How much ink lies on every pixel of `picture`, from the line drawing a model made after it."""
    height, width = picture.shape[:2]
    ink = line_drawing(drawn, "even")
    size = tuple(min(own, have) for own, have in zip((height, width), ink.shape))
    fit = align(_sized(picture, size), _sized(np.repeat(1 - ink[..., None], 3, 2), size))
    if not fit.trusted or abs(fit.dx) > FARTHEST * size[1] or abs(fit.dy) > FARTHEST * size[0]:
        return _sized(ink, (height, width))
    grown = height / size[0]
    laid = settle(np.repeat(ink[..., None], 3, 2), Fit(fit.dx * grown, fit.dy * grown, fit.scale, fit.score), (height, width))
    return laid[..., 0].astype(np.float32)


def _sized(plane: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    if plane.shape[:2] == size:
        return plane.astype(np.float32)
    layers = plane[..., None] if plane.ndim == 2 else plane
    done = [np.asarray(Image.fromarray(np.ascontiguousarray(layers[..., one], np.float32)).resize(size[::-1], Image.Resampling.LANCZOS)) for one in range(layers.shape[2])]
    return np.clip(done[0] if plane.ndim == 2 else np.stack(done, 2), 0, 1)
