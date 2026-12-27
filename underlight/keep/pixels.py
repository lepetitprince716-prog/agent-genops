from __future__ import annotations

import numpy as np
from PIL import Image

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
REFERENCE_SIDE = 1216.0


def _clean(value: np.ndarray, name: str) -> np.ndarray:
    array = np.asarray(value)
    if not np.issubdtype(array.dtype, np.floating):
        raise TypeError(f"{name} must hold floats in 0..1, got {array.dtype}")
    if min(array.shape[:2]) < 16:
        raise ValueError(f"{name} must be at least 16 px on each side, got {array.shape}")
    if not np.isfinite(array).all():
        raise ValueError(f"{name} holds NaN or infinite values")
    return np.clip(array, 0.0, 1.0).astype(np.float32)


def as_picture(value: np.ndarray, name: str) -> np.ndarray:
    if np.ndim(value) != 3 or np.shape(value)[2] != 3:
        raise ValueError(f"{name} must be HxWx3, got {np.shape(value)}")
    return _clean(value, name)


def as_rgba(value: np.ndarray, name: str) -> np.ndarray:
    if np.ndim(value) != 3 or np.shape(value)[2] != 4:
        raise ValueError(f"{name} must be HxWx4, got {np.shape(value)}")
    return _clean(value, name)


def as_coverage(value: np.ndarray, name: str) -> np.ndarray:
    if np.ndim(value) != 2:
        raise ValueError(f"{name} must be HxW, got {np.shape(value)}")
    return _clean(value, name)


def same_size(first: np.ndarray, second: np.ndarray, names: str) -> None:
    if first.shape[:2] != second.shape[:2]:
        raise ValueError(f"{names} differ in size: {first.shape[:2]} and {second.shape[:2]}")


def unit(shape: tuple[int, ...]) -> float:
    return max(shape[:2]) / REFERENCE_SIDE


def resize(plane: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    if plane.shape[:2] == size:
        return plane
    if plane.ndim == 3:
        return np.stack([resize(plane[..., c], size) for c in range(plane.shape[2])], axis=-1)
    height, width = size
    return np.asarray(Image.fromarray(plane).resize((width, height), Image.Resampling.HAMMING), np.float32)


def within(shape: tuple[int, ...], longest: int) -> tuple[int, int]:
    ratio = min(1.0, longest / max(shape[:2]))
    return max(8, round(shape[0] * ratio)), max(8, round(shape[1] * ratio))
