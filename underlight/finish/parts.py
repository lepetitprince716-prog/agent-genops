"""Finds faces, hands and eyes in a picture, drawn or photographed, on the processor."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import torch
import torch.nn.functional as F

from .onnx_file import Network
from .places import Found, Part

Manner = Literal["drawing", "photo"]
FILES = {
    "face": ("anime_face_detect_v1.4_s.onnx", 0.307),
    "hand": ("anime_hand_detect_v1.0_s.onnx", 0.395),
    "eye": ("anime_eye_detect_v1.0_n.onnx", 0.3),
}
"""The network for each part, and how sure it has to be. The numbers come with the networks."""
PHOTOGRAPHED = ("face_detection_yunet_2023mar.onnx", 0.8)
MANNER = "anime_real_cls_mobilenetv3_v1.4.onnx"
NAMES = (*(name for name, _ in FILES.values()), PHOTOGRAPHED[0], MANNER)
_LONGEST_SIDE = 1280
_GRID = 32
_SAME = 0.5
_TO_SPREAD = 0.2089
"""From the mean of this ripple to the spread of the grain, after Immerkaer."""
_GRAIN = 0.8
_CALM_PLACE = 16

Files = Callable[[str], Path]


def find(colours: np.ndarray, wanted: Iterable[Part], file: Files) -> list[Found]:
    """The places in a picture whose red, green and blue go from 0 to 1, from left to right."""
    picture = _fitted(colours)
    found: list[Found] = []
    for part in dict.fromkeys(wanted):
        name, sure = FILES[part]
        if part == "face" and manner(colours, file) == "photo":
            found += _once(_photographed(picture, _network(file(PHOTOGRAPHED[0])), PHOTOGRAPHED[1]))
        else:
            found += _once(_drawn(picture, part, _network(file(name)), sure))
    return sorted(found, key=lambda one: (one.left + one.right, one.top))


def manner(colours: np.ndarray, file: Files) -> Manner:
    """Whether a picture is drawn or photographed. What was painted or rendered counts as drawn unless it looks like a photo."""
    small = F.interpolate(_batch(colours), size=(384, 384), mode="bilinear", antialias=True, align_corners=False)
    drawn, photographed = next(iter(_network(file(MANNER))(small * 2 - 1).values()))[0].tolist()
    return "photo" if photographed > drawn else "drawing"


def is_grainy(colours: np.ndarray) -> bool:
    """Paper, paint and film lie as fine grain even over the calm places of a picture. Flat colour and clean lines have none there."""
    if min(colours.shape[:2]) < _CALM_PLACE + 2:  # not one place with its rim
        return False
    grey = _batch(colours).mean(1, keepdim=True) * 255
    ripple = torch.tensor([[1.0, -2, 1], [-2, 4, -2], [1, -2, 1]])[None, None]
    fine = F.avg_pool2d(F.conv2d(grey, ripple).abs(), _CALM_PLACE) * _TO_SPREAD
    return torch.quantile(fine, 0.25).item() > _GRAIN


@lru_cache(maxsize=5)
def _network(path: Path) -> Network:
    return Network(path)


def _batch(colours: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(np.ascontiguousarray(colours[..., :3], np.float32)).movedim(-1, 0)[None]


def _fitted(colours: np.ndarray) -> torch.Tensor:
    height, width = colours.shape[:2]
    scale = min(1, _LONGEST_SIDE / max(width, height))
    size = tuple(max(1, round(side * scale / _GRID)) * _GRID for side in (height, width))
    return F.interpolate(_batch(colours), size=size, mode="bilinear", antialias=True, align_corners=False)


def _drawn(picture: torch.Tensor, part: Part, network: Network, sure: float) -> list[Found]:
    height, width = picture.shape[2:]
    told = network(picture)["output0"][0]
    return [
        Found(part, max(0, (x - wide / 2) / width), max(0, (y - high / 2) / height), min(1, (x + wide / 2) / width), min(1, (y + high / 2) / height), score)
        for x, y, wide, high, score in told[:, told[4] > sure].T.tolist()
    ]


def _photographed(picture: torch.Tensor, network: Network, sure: float) -> list[Found]:
    """This one wants blue first and numbers up to 255, and answers for each cell of three grids."""
    height, width = picture.shape[2:]
    told = network(picture[:, [2, 1, 0]] * 255)
    found = []
    for cell in (8, 16, 32):
        score = (told[f"cls_{cell}"][0, :, 0].clamp(0, 1) * told[f"obj_{cell}"][0, :, 0].clamp(0, 1)).sqrt()
        for place in torch.nonzero(score > sure)[:, 0].tolist():
            down, across = divmod(place, width // cell)
            x, y, wide, high = told[f"bbox_{cell}"][0, place].tolist()
            x, y, wide, high = (across + x) * cell, (down + y) * cell, float(np.exp(wide)) * cell, float(np.exp(high)) * cell
            found.append(Found("face", max(0, (x - wide / 2) / width), max(0, (y - high / 2) / height), min(1, (x + wide / 2) / width), min(1, (y + high / 2) / height), score[place].item()))
    return found


def _once(found: list[Found]) -> list[Found]:
    """What was found twice counts once. The surer one stays."""
    kept: list[Found] = []
    for one in sorted(found, key=lambda one: -one.sure):
        if all(shared(one.box, other.box) < _SAME for other in kept):
            kept.append(one)
    return kept


def shared(one: tuple[float, ...], other: tuple[float, ...]) -> float:
    """What two boxes have in common, as a share of the smaller one."""
    wide, high = min(one[2], other[2]) - max(one[0], other[0]), min(one[3], other[3]) - max(one[1], other[1])
    if wide <= 0 or high <= 0:
        return 0.0
    return wide * high / min((box[2] - box[0]) * (box[3] - box[1]) for box in (one, other))
