"""The one rule for light. `desk/page/lamp/shade.js` says the same to the graphics card; `test_light.py` holds them together."""
from __future__ import annotations

import os
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..keep import brighten
from .forms import Forms
from .lamps import Lamp

WARM = np.array([1.62, 0.90, 0.32], np.float32)
COLD = np.array([0.55, 1.02, 2.10], np.float32)
FAR = -0.75
"""The far distance is a flat sheet back here, behind every lamp. What the depth model tells of skies and seas is a guess."""
_ROWS = 64


def lit(picture: np.ndarray, forms: Forms, lamps: Iterable[Lamp], background: bool = False) -> np.ndarray:
    return brighten(picture, gain(forms, tuple(lamps), background, picture.shape[:2]))


def gain(forms: Forms, lamps: tuple[Lamp, ...], background: bool, size: tuple[int, int]) -> np.ndarray:
    """How many times its own light every pixel gets, for red, green and blue."""
    lamps = tuple(lamp for lamp in lamps if lamp.strength > 0)
    result = np.ones((*size, 3), np.float32)
    if lamps:
        def strip(top: int) -> None:
            result[top : top + _ROWS] = _rows(forms, lamps, background, size, top, min(top + _ROWS, size[0]))

        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as hands:
            list(hands.map(strip, range(0, size[0], _ROWS)))
    return result


def _rows(forms: Forms, lamps: tuple[Lamp, ...], background: bool, size: tuple[int, int], top: int, bottom: int) -> np.ndarray:
    height, width = size
    side = max(size)
    down, across = np.meshgrid(np.arange(top, bottom, dtype=np.float32) + 0.5, np.arange(width, dtype=np.float32) + 0.5, indexing="ij")
    lean, stands, near, rim = (_at(plane, down / height, across / width) for plane in (forms.lean, forms.height, forms.near, forms.rim))
    up = np.sqrt(np.maximum(1 - (lean**2).sum(-1), 0.0025))

    most = 1 - np.prod([1 - lamp.strength for lamp in lamps])
    shade = 1 - 0.68 * most
    total = np.full((*lean.shape[:2], 3), shade, np.float32)
    behind = total.copy() if background else 1.0
    for lamp in lamps:
        to_x, to_y = (lamp.x * width - across) / side, (lamp.y * height - down) / side
        to_z = lamp.out - stands
        away = np.sqrt(to_x**2 + to_y**2 + to_z**2 + 0.0036)
        facing = (lean[..., 0] * to_x + lean[..., 1] * to_y + up * to_z) / away
        round_the_corner = 0.42 * (1 - lamp.hard)
        falls = np.clip((facing + round_the_corner) / (1 + round_the_corner), 0, 1)
        crisp = np.clip((facing + 0.02) / 0.22, 0, 1)
        falls = falls + (crisp * crisp * (3 - 2 * crisp) * 0.85 - falls) * lamp.hard
        back = to_z / away
        along = (rim[..., 0] * to_x + rim[..., 1] * to_y) / away - 0.4 * np.hypot(rim[..., 0], rim[..., 1]) * back
        edge = 3.2 * np.maximum(along, 0) * np.clip(0.4 - 1.6 * back, 0, 1)
        fades = 1.25 / (1 + (away / 0.85) ** 2)
        total += (2.3 * lamp.strength * (falls + edge) * fades)[..., None] * _colour(lamp.warm)
        if background:
            to_far = lamp.out - FAR
            away = to_x**2 + to_y**2 + to_far**2 + 0.0036
            behind += (2.3 * lamp.strength * to_far / np.sqrt(away) * 1.25 / (1 + away / 0.85**2))[..., None] * _colour(lamp.warm)
    return behind + (total - behind) * near[..., None]


def _colour(warm: float) -> np.ndarray:
    end = WARM if warm > 0 else COLD
    return 1 + (end - 1) * abs(warm)


def _at(plane: np.ndarray, down: np.ndarray, across: np.ndarray) -> np.ndarray:
    """Between four points, the way a graphics card reads a picture."""
    height, width = plane.shape[:2]
    y, x = down * height - 0.5, across * width - 0.5
    y0, x0 = np.floor(y).astype(np.int32), np.floor(x).astype(np.int32)
    fy, fx = (y - y0).astype(np.float32), (x - x0).astype(np.float32)
    if plane.ndim == 3:
        fy, fx = fy[..., None], fx[..., None]
    rows, columns = [np.clip(y0 + n, 0, height - 1) for n in (0, 1)], [np.clip(x0 + n, 0, width - 1) for n in (0, 1)]
    upper = plane[rows[0], columns[0]] * (1 - fx) + plane[rows[0], columns[1]] * fx
    lower = plane[rows[1], columns[0]] * (1 - fx) + plane[rows[1], columns[1]] * fx
    return upper * (1 - fy) + lower * fy
