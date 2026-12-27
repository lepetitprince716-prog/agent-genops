import numpy as np


def _floats(value: np.ndarray, name: str) -> np.ndarray:
    array = np.asarray(value)
    if array.dtype.kind == "u":
        raise TypeError(f"{name} must hold floats in 0..1, not {array.dtype}")
    array = array.astype(np.float32, copy=False)
    if array.size == 0:
        raise ValueError(f"{name} is empty")
    if not np.isfinite(array).all():
        raise ValueError(f"{name} contains NaN or infinity")
    return np.clip(array, 0.0, 1.0)


def coverage(value: np.ndarray, name: str, shape: tuple[int, int] | None = None) -> np.ndarray:
    array = _floats(value, name)
    if array.ndim != 2:
        raise ValueError(f"{name} must be HxW, got {array.shape}")
    _same_size(array, name, shape)
    return array


def picture(
    value: np.ndarray, name: str, shape: tuple[int, int] | None = None, channels: int = 3
) -> np.ndarray:
    array = _floats(value, name)
    if array.ndim != 3 or array.shape[2] != channels:
        raise ValueError(f"{name} must be HxWx{channels}, got {array.shape}")
    _same_size(array, name, shape)
    return array


def label_map(value: np.ndarray) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim != 2 or array.size == 0 or array.dtype.kind not in "iu":
        raise ValueError("labels must be a non-empty HxW integer map")
    return array


def _same_size(array: np.ndarray, name: str, shape: tuple[int, int] | None) -> None:
    if shape is not None and array.shape[:2] != shape:
        raise ValueError(f"{name} is {array.shape[:2]}, expected {shape}")


def scale(shape: tuple[int, ...]) -> float:
    return float(np.sqrt(shape[0] * shape[1])) / 1024.0
