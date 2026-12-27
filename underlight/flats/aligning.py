import numpy as np
from scipy import ndimage

from .checks import scale

_SAMPLES = 60000


def offset(marks: np.ndarray, picture: np.ndarray) -> tuple[int, int]:
    """How many rows and columns the picture sits away from the drawn marks."""
    points = np.argwhere(marks)
    if len(points) < 50:
        return 0, 0
    size = scale(marks.shape)
    tone = picture.mean(2)
    span = 2 * int(round(5 * size)) + 3
    signal = ndimage.grey_closing(tone, (span, span)) - tone
    slope = np.hypot(ndimage.sobel(tone, 0), ndimage.sobel(tone, 1)) / 8
    signal = ndimage.gaussian_filter(np.minimum(signal + slope, 0.25), 0.7 * size + 0.3)
    reach = int(np.ceil(6 * max(size, 0.6)))
    signal = np.pad(signal, reach, mode="edge")
    points = points[:: max(1, len(points) // _SAMPLES)] + reach
    steps = range(-reach, reach + 1)
    score = np.array(
        [[signal[points[:, 0] + dy, points[:, 1] + dx].mean() for dx in steps] for dy in steps]
    )
    dy, dx = np.unravel_index(score.argmax(), score.shape)
    # Without a clear win over staying put, the marks say nothing about a shift.
    if score[dy, dx] < 1.08 * score[reach, reach]:
        return 0, 0
    return int(dy) - reach, int(dx) - reach


def moved(array: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """Shift by whole pixels, repeating the border."""
    if dy == 0 and dx == 0:
        return array
    height, width = array.shape[:2]
    rows = (np.arange(height) - dy).clip(0, height - 1)
    columns = (np.arange(width) - dx).clip(0, width - 1)
    return array[rows][:, columns]
