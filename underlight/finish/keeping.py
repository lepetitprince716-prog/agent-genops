"""Where a picture is finer than what a model made of it: paper, strokes and freckles in a place that was large and clear already."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter

_FINE = 0.8
_AROUND = 5.0
_SOFT = 4.0
_LOST = (0.05, 0.25)
_THERE = (0.3 / 255, 0.8 / 255)
_LARGE = (70, 140)
"""Pixels along the longer side. What is fine in a smaller place is the edge of its pixels and no paper."""


def finer(old: np.ndarray, new: np.ndarray, size: float) -> np.ndarray:
    """How much of `old` stays at each pixel of a place `size` pixels long: 1 where `new` has clearly less fine detail, 0 where it has as much or more."""
    large = _between(size, _LARGE)
    if not large:
        return np.zeros(old.shape[:2], np.float32)
    before, after = _detail(old), _detail(new)
    lost = 1 - after / np.maximum(before, 1e-6)
    return gaussian_filter(large * _between(lost, _LOST) * _between(before, _THERE), _SOFT)


def _detail(colours: np.ndarray) -> np.ndarray:
    grey = colours.mean(2)
    return np.sqrt(gaussian_filter((grey - gaussian_filter(grey, _FINE)) ** 2, _AROUND))


def _between(value: np.ndarray | float, ends: tuple[float, float]) -> np.ndarray:
    return np.clip((value - ends[0]) / (ends[1] - ends[0]), 0, 1)
