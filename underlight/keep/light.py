from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter, grey_closing, grey_opening, maximum_filter

from .pixels import LUMA, as_coverage, as_picture, same_size, unit

SOFTNESS = 0.02
EDGE = 0.03
SHOULDER = 4.0
DARK = 0.004
PASSES = 3


def _linear(encoded: np.ndarray) -> np.ndarray:
    return np.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4).astype(np.float32)


def _encoded(linear: np.ndarray) -> np.ndarray:
    return np.where(linear <= 0.0031308, linear * 12.92, 1.055 * np.maximum(linear, 1e-9) ** (1 / 2.4) - 0.055).astype(np.float32)


def without_strokes(picture: np.ndarray, width: int) -> np.ndarray:
    return grey_opening(grey_closing(picture, (width, width, 1)), (width, width, 1))


def _spread(values: np.ndarray, link: np.ndarray, reach: float) -> np.ndarray:
    count = values.shape[0]
    pull = reach * link[..., None]
    ratio = np.empty((count - 1, values.shape[1], 1), np.float32)
    result = np.empty_like(values)
    pivot = 1.0 + pull[0]
    result[0] = values[0] / pivot
    for i in range(1, count):
        ratio[i - 1] = pull[i - 1] / pivot
        ahead = pull[i] if i < count - 1 else 0.0
        pivot = 1.0 + ahead + pull[i - 1] * (1.0 - ratio[i - 1])
        result[i] = (values[i] + pull[i - 1] * result[i - 1]) / pivot
    for i in range(count - 2, -1, -1):
        result[i] += ratio[i] * result[i + 1]
    return result


def smooth(field: np.ndarray, trust: np.ndarray, guide: np.ndarray, sigma: float) -> np.ndarray:
    """Weighted smoothing that stops at the guide's edges, after Min et al. 2014, Fast Global Image Smoothing."""
    link_down = np.exp(-np.abs(np.diff(guide, axis=0)).max(axis=2) / EDGE) + 1e-5
    link_across = (np.exp(-np.abs(np.diff(guide, axis=1)).max(axis=2) / EDGE) + 1e-5).T
    stack = np.concatenate([field * trust[..., None], trust[..., None]], axis=2)
    for step in range(PASSES):
        reach = sigma * sigma / 2 * 3.0 * 4.0 ** (PASSES - 1 - step) / (4.0**PASSES - 1)
        stack = np.ascontiguousarray(_spread(stack, link_down, reach).transpose(1, 0, 2))
        stack = np.ascontiguousarray(_spread(stack, link_across, reach).transpose(1, 0, 2))
    return stack[..., :-1] / stack[..., -1:]


def _light_field(original: np.ndarray, relit: np.ndarray, matte: np.ndarray | None, softness: float) -> np.ndarray:
    scale = unit(original.shape)
    width = 2 * max(1, round(3 * scale)) + 1
    before = without_strokes(original, width)
    after = without_strokes(relit, width)
    before_linear, after_linear = _linear(before), _linear(after)
    field = np.log((after_linear + DARK) / (before_linear + DARK))

    rise = np.zeros(original.shape[:2], np.float32)
    for picture in (before, after):
        luma = gaussian_filter(picture @ LUMA, 0.7 * max(1.0, scale), mode="nearest")
        down, across = np.gradient(luma)
        rise = np.maximum(rise, np.hypot(down, across))
    band = maximum_filter(rise * scale, size=width)
    trust = 1.0 / (1.0 + (band / 0.02) ** 2)
    trust *= 0.05 + np.minimum(before_linear @ LUMA, 0.25) / 0.25
    trust = np.maximum(trust, 1e-3).astype(np.float32)

    sigma = softness * max(original.shape[:2])
    if matte is None:
        return smooth(field, trust, before, sigma)
    inside = smooth(field, trust * matte**4 + 1e-6, before, sigma)
    outside = smooth(field, trust * (1 - matte) ** 4 + 1e-6, before, sigma)
    return inside * matte[..., None] + outside * (1 - matte[..., None])


def _lit(linear: np.ndarray, gain: np.ndarray) -> np.ndarray:
    raised = linear * gain
    room = np.maximum(1.0 - gain**-SHOULDER, 0.0)
    return raised / (1.0 + raised**SHOULDER * room) ** (1 / SHOULDER)


def brighten(original: np.ndarray, gain: np.ndarray) -> np.ndarray:
    """Give every pixel this many times its light. What would grow too bright rolls off instead of burning out."""
    return np.clip(_encoded(_lit(_linear(original), gain)), 0.0, 1.0)


def carry_light(
    original: np.ndarray,
    relit: np.ndarray,
    matte: np.ndarray | None = None,
    softness: float | None = None,
    strength: float = 1.0,
) -> np.ndarray:
    """Multiply the soft light of relit onto original.

    softness is the blur radius as a share of the longer side. The two pictures must already
    lie on the same grid.
    """
    original = as_picture(original, "original")
    relit = as_picture(relit, "relit")
    same_size(original, relit, "original and relit")
    if matte is not None:
        matte = as_coverage(matte, "matte")
        same_size(original, matte, "original and matte")
    softness = SOFTNESS if softness is None else float(softness)
    if not 0.001 <= softness <= 0.25:
        raise ValueError(f"softness must be between 0.001 and 0.25, got {softness}")
    if not 0.0 <= strength <= 2.0:
        raise ValueError(f"strength must be between 0 and 2, got {strength}")
    if strength == 0.0:
        return original
    field = _light_field(original, relit, matte, softness)
    return brighten(original, np.exp(strength * field))
