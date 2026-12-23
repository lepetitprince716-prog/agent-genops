"""How a solid thing looks: its cover, from any side, and the first sight of it while it is still being made."""
from __future__ import annotations

from typing import Any

import numpy as np

NAME = "it"
LENS, TURN, UP, ROOM = 60, 30, 10, 1.08
"""Where one stands at first when no picture tells it, as `desk/page/turntable/turntable.js` has it. Change both."""
LAMP = {"height": 42, "strength": 0.75}
GROUND = [0.78, 0.82, 0.8]
BESIDE_US = -48
"""The lamp stands to the left of whoever looks."""
SIDES = {"front": 0, "right": 90, "behind": 180, "left": 270}


def staged(of: str, camera: dict[str, Any], size: tuple[int, int] = (1024, 1024), lamp: dict[str, Any] | None = None) -> dict[str, Any]:
    """The thing alone on a stage. `camera` is in the words of the stage."""
    return {"size": list(size), "things": [{"name": NAME, "shape": "solid", "of": of}], "camera": camera, **({"lamp": lamp} if lamp else {})}


def begins(of: str) -> tuple[float, float]:
    """As the picture showed it, or a little from the side."""
    from .keeping import kept

    shown = kept(of).shown
    return float(shown.get("turn", TURN)), float(shown.get("up", UP))


def stand(of: str, turn: float | None = None, up: float | None = None) -> dict[str, Any]:
    """The place from where all of it is in the picture, whichever way it is turned."""
    from .keeping import size_of

    first = begins(of)
    turn, up = first[0] if turn is None else turn, first[1] if up is None else up
    wide, high, deep = size_of(of)
    a, b = np.radians(turn), np.radians(up)
    far = _far(np.hypot(wide, deep) / 2, high / 2, b)
    return {"at": [round(float(np.sin(a) * np.cos(b) * far), 4), round(float(np.cos(a) * np.cos(b) * far), 4)], "height": round(float(max(high / 2 + np.sin(b) * far, 0.02)), 4), "lens": LENS, "looks_at": [0, round(high / 2, 4), 0]}


def _far(reach: float, half: float, up: float) -> float:
    """As near as it goes without cutting anything off while the thing turns once round."""
    around = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    level = np.array([[-half], [half]])
    down = np.abs(level * np.cos(up) - reach * np.sin(around) * np.sin(up))
    return float((level * np.sin(up) + reach * np.sin(around) * np.cos(up) + np.maximum(np.abs(reach * np.cos(around)), down) * LENS / 18).max() * ROOM)


def shown(of: str, camera: dict[str, Any] | None = None, size: tuple[int, int] = (1024, 1024), lamp: dict[str, Any] | None = None) -> np.ndarray:
    """In its colours and its light, on the ground of its picture, drawn twice as large for smooth edges."""
    from ..stage import pictures, scene
    from .keeping import kept

    camera = camera or stand(of)
    lamp = lamp or {**LAMP, "comes_from": round((float(np.degrees(np.arctan2(*camera["at"]))) + BESIDE_US + 180) % 360 - 180, 1)}
    double = pictures.painted(scene.read(staged(of, camera, (size[0] * 2, size[1] * 2), lamp)), kept(of).shown.get("ground", GROUND)).astype(np.uint16)
    rows, columns = size[1], size[0]
    return ((double[0::2, 0::2] + double[1::2, 0::2] + double[0::2, 1::2] + double[1::2, 1::2] + 2) // 4).astype(np.uint8)[:rows, :columns]


def around(of: str, side: int = 512) -> np.ndarray:
    """From the front, the right, behind and the left, in one picture."""
    four = [shown(of, stand(of, turn, UP), (side, side)) for turn in SIDES.values()]
    return np.concatenate([np.concatenate(four[:2], 1), np.concatenate(four[2:], 1)])


def first_sight(points: np.ndarray, side: int = 640) -> np.ndarray:
    """A cloud of places as something like clay, in a moment: the nearest place counts, and the slope between neighbours is the light."""
    x, y, z = _seen_from_the_front(points).T
    fine = min(side, max(56, int(np.sqrt(len(points)) * 0.36)))
    across, under = (((x * 0.74 + 0.5) * fine).astype(int).clip(0, fine - 1), ((0.5 - y * 0.74) * fine).astype(int).clip(0, fine - 1))
    near = np.full(fine * fine, -np.inf)
    np.maximum.at(near, under * fine + across, z)
    near = near.reshape(fine, fine)
    there = np.isfinite(near)
    there |= sum(np.roll(there, by, axis).astype(int) for by, axis in _BESIDE) >= 3
    deep, share = np.where(np.isfinite(near), near, 0), np.isfinite(near).astype(float)
    for _ in range(2):
        deep, share = (one + sum(np.roll(one, by, axis) for by, axis in _BESIDE) for one in (deep, share))
    return _as_clay(deep / np.maximum(share, 1e-9) * fine * 0.74, there, side)


_BESIDE = ((1, 0), (-1, 0), (1, 1), (-1, 1))


def _seen_from_the_front(points: np.ndarray) -> np.ndarray:
    turn, down = np.radians(-30), np.radians(14)
    low, high = points.min(0), points.max(0)
    x, y, z = ((points - (low + high) / 2) / max(float((high - low).max()), 1e-9)).T
    x, z = x * np.cos(turn) + z * np.sin(turn), z * np.cos(turn) - x * np.sin(turn)
    return np.stack([x, y * np.cos(down) - z * np.sin(down), z * np.cos(down) + y * np.sin(down)], 1)


def _as_clay(deep: np.ndarray, there: np.ndarray, side: int) -> np.ndarray:
    from PIL import Image

    down, right = np.gradient(deep)
    light = np.clip((right * 0.55 + down * 0.5 + 0.72) / np.sqrt(right**2 + down**2 + 1), 0, 1)
    return np.asarray(Image.fromarray(np.where(there, 70 + 165 * light, 38).astype(np.uint8)).resize((side, side), Image.BICUBIC).convert("RGB"))


def first_blocks(cells: np.ndarray, side: int = 640) -> np.ndarray:
    """The rough form, cube by cube."""
    from ..stage.drawing import seen

    filled = {tuple(cell) for cell in cells.tolist()}
    points, looks = [], []
    for axis in range(3):
        for way in (-1, 1):
            look = np.zeros(3)
            look[axis] = way
            open_ = cells[[tuple(cell) not in filled for cell in (cells + look.astype(int)).tolist()]]
            one, two = np.roll(np.abs(look), 1) / 2, np.roll(np.abs(look), 2) / 2
            corners = open_[:, None] + look / 2 + np.array([-one - two, one - two, one + two, two - one])
            points.append(corners.reshape(-1, 3))
            looks.append(np.repeat(look[None], len(corners) * 4, 0))
    points, looks = _seen_from_the_front(np.concatenate(points)), np.concatenate(looks)
    quads = np.arange(len(points)).reshape(-1, 4)
    faces = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    whose = seen(points * (1, 1, -1), looks, faces, np.arange(len(faces)), side, side, side * 0.74, flat=True).whose
    light = 0.28 + 0.66 * np.clip(looks[faces[np.maximum(whose, 0), 0]] @ (-0.35, 0.8, 0.5), 0, 1)
    return np.repeat(np.where(whose >= 0, light * 255, 38).astype(np.uint8)[..., None], 3, -1)
