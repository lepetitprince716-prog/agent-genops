import numpy as np

from .pictures import as_picture, resample
from .targets import Orientation, Target, resolve


def crop_window(width: int, height: int, aspect: float, focus: tuple[float, float], zoom: float) -> tuple[float, float, float, float]:
    """Largest rectangle of `aspect` (w/h) inside the picture, shrunk by `zoom`, centred on `focus` as far as the edges allow."""
    fx, fy = focus
    if not (0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0):
        raise ValueError("focus is (x, y) with both in 0..1")
    if not (1.0 <= zoom < float("inf")):
        raise ValueError("zoom is 1 or more")
    w = min(float(width), height * aspect) / zoom
    h = w / aspect
    left = min(max(fx * width - w / 2, 0.0), width - w)
    top = min(max(fy * height - h / 2, 0.0), height - h)
    return left, top, left + w, top + h


def crop_to(
    picture: np.ndarray,
    target: str | Target,
    focus: tuple[float, float] = (0.5, 0.4),
    zoom: float = 1.0,
    orientation: Orientation = "auto",
) -> np.ndarray:
    """Pixel targets come out at exactly their listed size. Paper targets keep the picture's own pixels, only trimmed to the paper's shape."""
    source = as_picture(picture)
    height, width = source.shape[:2]
    target = resolve(target)
    target_w, target_h = target.size_for(width, height, orientation)
    left, top, right, bottom = crop_window(width, height, target_w / target_h, focus, zoom)
    if target.unit == "px":
        return resample(source, (left, top, right, bottom), (int(target_w), int(target_h)))
    out_w, out_h = max(1, round(right - left)), max(1, round(bottom - top))
    x = min(max(round(left), 0), width - out_w)
    y = min(max(round(top), 0), height - out_h)
    return source[y:y + out_h, x:x + out_w].copy()
