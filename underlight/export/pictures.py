from pathlib import Path

import numpy as np
from PIL import Image

LANCZOS = Image.Resampling.LANCZOS


def as_picture(picture: np.ndarray) -> np.ndarray:
    array = np.asarray(picture)
    if array.ndim != 3 or array.shape[2] not in (3, 4) or 0 in array.shape:
        raise ValueError(f"a picture is HxWx3 or HxWx4, got shape {array.shape}")
    if array.dtype == np.uint8:
        return array.astype(np.float32) / 255.0
    if array.dtype.kind != "f":
        raise ValueError(f"a picture is float in 0..1 or uint8, got {array.dtype}")
    if not np.isfinite(array).all():
        raise ValueError("the picture contains NaN or infinity")
    return np.clip(array, 0.0, 1.0).astype(np.float32)


def on_white(picture: np.ndarray) -> np.ndarray:
    if picture.shape[2] == 3:
        return picture
    alpha = picture[..., 3:]
    return picture[..., :3] * alpha + (1.0 - alpha)


def to_bytes(picture: np.ndarray) -> np.ndarray:
    return (picture * 255.0 + 0.5).astype(np.uint8)


def resample(picture: np.ndarray, box: tuple[float, float, float, float], size: tuple[int, int]) -> np.ndarray:
    """Read the source rectangle `box` (left, top, right, bottom) into `size` (width, height)."""
    height, width = picture.shape[:2]
    left, top, right, bottom = box
    box = (max(left, 0.0), max(top, 0.0), min(right, float(width)), min(bottom, float(height)))
    if box == (round(box[0]), round(box[1]), round(box[0]) + size[0], round(box[1]) + size[1]):
        x, y = round(box[0]), round(box[1])
        return picture[y:y + size[1], x:x + size[0]].copy()
    alpha = picture[..., 3] if picture.shape[2] == 4 else None

    def channel(plane: np.ndarray) -> np.ndarray:
        image = Image.fromarray(np.ascontiguousarray(plane, dtype=np.float32))
        return np.asarray(image.resize(size, LANCZOS, box=box), dtype=np.float32)

    if alpha is None:
        return np.clip(np.stack([channel(picture[..., i]) for i in range(3)], axis=2), 0.0, 1.0)
    cover = np.clip(channel(alpha), 0.0, 1.0)
    colour = np.stack([channel(picture[..., i] * alpha) for i in range(3)], axis=2)
    colour = np.where(cover[..., None] > 1e-4, colour / np.maximum(cover[..., None], 1e-4), 0.0)
    return np.dstack([np.clip(colour, 0.0, 1.0), cover]).astype(np.float32)


def as_path(path: str | Path) -> Path:
    return Path(path).expanduser()
