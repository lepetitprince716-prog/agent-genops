"""Pictures for the tests, made here: what colour work goes wrong on first."""
from __future__ import annotations

import colorsys

import numpy as np


def ramp(size: int = 256) -> np.ndarray:
    """Every grey there is, from black to white."""
    return np.repeat(np.tile(np.linspace(0, 1, size, dtype=np.float32), (size // 4, 1))[..., None], 3, 2)


def chart(size: int = 240) -> np.ndarray:
    """All hues across, from pale to full and from full to nearly black going down."""
    rows = []
    for down in range(12):
        full, bright = min(1, (down + 1) / 6), min(1, (12 - down) / 6)
        rows.append([colorsys.hsv_to_rgb(hue / 24, full, bright) for hue in range(24)])
    patches = np.array(rows, np.float32)
    return patches.repeat(size // 24, 0).repeat(size // 24, 1)


def flat() -> np.ndarray:
    """A drawing with lines and a few flat colours."""
    picture = np.full((200, 240, 3), (0.96, 0.93, 0.88), np.float32)
    for number, colour in enumerate([(0.86, 0.2, 0.16), (0.98, 0.8, 0.2), (0.12, 0.36, 0.7), (0.95, 0.76, 0.66)]):
        picture[30 + number * 10 : 160, 20 + number * 50 : 60 + number * 50] = colour
        picture[30 + number * 10 : 160, 18 + number * 50 : 20 + number * 50] = 0.06
    return picture


def _soft(size: int, seed: int) -> np.ndarray:
    from scipy.ndimage import gaussian_filter

    noise = gaussian_filter(np.random.default_rng(seed).random((size, size)), size / 12)
    return ((noise - noise.min()) / np.ptp(noise)).astype(np.float32)[..., None]


def snow(size: int = 220) -> np.ndarray:
    return np.array([0.84, 0.89, 0.95], np.float32) + _soft(size, 1) * np.array([0.15, 0.105, 0.05], np.float32)


def night(size: int = 220) -> np.ndarray:
    picture = _soft(size, 2) ** 2 * np.array([0.07, 0.09, 0.17], np.float32) + np.float32(0.01)
    picture[100:112, 60:70] = (1, 0.8, 0.45)
    return picture


def skin(size: int = 220) -> np.ndarray:
    """A face by lamplight, from the lit side to the shade, and lips."""
    light = 0.18 + 0.82 * _soft(size, 3)
    picture = light * np.array([0.98, 0.7, 0.52], np.float32)
    picture[130:150, 80:140] = light[130:150, 80:140] * np.array([0.9, 0.28, 0.26], np.float32)
    return picture


def sky(size: int = 256) -> np.ndarray:
    """A clear sky, where every step that is too large shows as a band."""
    down = np.linspace(0, 1, size, dtype=np.float32)[:, None, None]
    return np.repeat((1 - down) * np.array([0.16, 0.36, 0.72], np.float32) + down * np.array([0.82, 0.88, 0.94], np.float32), size, 1)


def leaves(size: int = 220) -> np.ndarray:
    return _soft(size, 4) * np.array([0.55, 0.8, 0.2], np.float32) + (1 - _soft(size, 5)) * np.array([0.06, 0.12, 0.05], np.float32)


PICTURES = {"flat": flat, "night": night, "snow": snow, "skin": skin, "greys": ramp, "chart": chart, "sky": sky, "leaves": leaves}
