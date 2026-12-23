"""How a solid thing looks: its cover, from any side, and the first sight of it while it is still being made."""
from __future__ import annotations

from typing import Any

import numpy as np

NAME = "it"
LENS, TURN, UP = 60, 30, 10
"""Where one stands at first, as `desk/page/turntable/turntable.js` has it. Change both."""
SIDES = {"front": 0, "right": 90, "behind": 180, "left": 270}


def staged(of: str, camera: dict[str, Any], size: tuple[int, int] = (1024, 1024), lamp: dict[str, Any] | None = None) -> dict[str, Any]:
    """The thing alone on a stage. `camera` is in the words of the stage."""
    return {"size": list(size), "things": [{"name": NAME, "shape": "solid", "of": of}], "camera": camera, **({"lamp": lamp} if lamp else {})}


def stand(of: str, turn: float = TURN, up: float = UP) -> dict[str, Any]:
    """The place from where all of it is in the picture, whichever way it is turned."""
    from .keeping import size_of

    wide, high, deep = size_of(of)
    far = max(np.hypot(wide, deep), high) / 2 * 1.12 / np.sin(np.arctan(18 / LENS))
    a, b = np.radians(turn), np.radians(up)
    return {"at": [round(float(np.sin(a) * np.cos(b) * far), 4), round(float(np.cos(a) * np.cos(b) * far), 4)], "height": round(float(max(high / 2 + np.sin(b) * far, 0.02)), 4), "lens": LENS, "looks_at": [0, round(high / 2, 4), 0]}


def shown(of: str, camera: dict[str, Any] | None = None, size: tuple[int, int] = (1024, 1024), lamp: dict[str, Any] | None = None) -> np.ndarray:
    """In its colours and its light, drawn twice as large for smooth edges."""
    from ..stage import pictures, scene

    double = pictures.painted(scene.read(staged(of, camera or stand(of), (size[0] * 2, size[1] * 2), lamp))).astype(np.uint16)
    rows, columns = size[1], size[0]
    return ((double[0::2, 0::2] + double[1::2, 0::2] + double[0::2, 1::2] + double[1::2, 1::2] + 2) // 4).astype(np.uint8)[:rows, :columns]


def around(of: str, side: int = 512) -> np.ndarray:
    """From the front, the right, behind and the left, in one picture."""
    four = [shown(of, stand(of, turn), (side, side)) for turn in SIDES.values()]
    return np.concatenate([np.concatenate(four[:2], 1), np.concatenate(four[2:], 1)])


def first_sight(points: np.ndarray, side: int = 640) -> np.ndarray:
    """A cloud of places as something like clay, in a moment: the nearest place counts, and the slope between neighbours is the light."""
    turn, down = np.radians(-30), np.radians(14)
    low, high = points.min(0), points.max(0)
    points = (points - (low + high) / 2) / max(float((high - low).max()), 1e-9)
    x, z = points[:, 0] * np.cos(turn) + points[:, 2] * np.sin(turn), points[:, 2] * np.cos(turn) - points[:, 0] * np.sin(turn)
    y, z = points[:, 1] * np.cos(down) - z * np.sin(down), z * np.cos(down) + points[:, 1] * np.sin(down)
    coarse = min(side, max(48, int(np.sqrt(len(points)) * 0.7)))
    across, under = (((x * 0.74 + 0.5) * coarse).astype(int).clip(0, coarse - 1), ((0.5 - y * 0.74) * coarse).astype(int).clip(0, coarse - 1))
    near = np.full(coarse * coarse, -np.inf)
    np.maximum.at(near, under * coarse + across, z)
    near = near.reshape(coarse, coarse)
    for _ in range(2):
        beside = np.max([np.roll(near, by, axis) for by, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1))], 0)
        near = np.where(np.isfinite(near), near, np.where(np.isfinite(beside) & (np.sum([np.isfinite(np.roll(near, by, axis)) for by, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1))], 0) >= 3), beside, -np.inf))
    there = np.isfinite(near)
    deep = np.where(there, near, 0) * coarse * 0.74
    right, up = np.gradient(deep, axis=1), -np.gradient(deep, axis=0)
    light = np.clip((right * 0.55 - up * 0.5 * -1 + 0.72) / np.sqrt(right**2 + up**2 + 1), 0, 1)
    out = np.where(there, 70 + 165 * light, 38).astype(np.uint8)
    from PIL import Image

    return np.asarray(Image.fromarray(out).resize((side, side), Image.BICUBIC).convert("RGB"))
