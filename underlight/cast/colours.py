"""Which colours of a figure cannot be found again in a new picture of them. It speaks only of strong colours, and says nothing where the light could be the reason."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from PIL import Image

from ..flats.areas import as_hex
from ..flats.colour import oklab

_SIDE = 360
_STRONG = 0.075
_SMALLEST = 0.006
_NEAR = 28.0
_STILL = 0.45
_ENOUGH = 0.00025
_TINTED = 0.05


@dataclass(frozen=True)
class Colour:
    """`share` is how much of the figure has it, `at` how far down the figure it lies, from 0 to 1."""

    hex: str
    share: float
    at: float


def strong(figure: np.ndarray, cover: np.ndarray | None = None) -> list[Colour]:
    """The strong colours of a figure, the largest first. Without `cover`, what lies along the edge of the picture counts as its background."""
    small, cover = _small(figure), None if cover is None else _small(cover) > 0.5
    lab = oklab(small)
    chroma, hue = np.hypot(lab[..., 1], lab[..., 2]), np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
    inside = np.ones(chroma.shape, bool) if cover is None else cover
    vivid, found = inside & (chroma > _STRONG), []
    left = vivid.copy()
    edge = np.zeros(vivid.shape, bool)
    if cover is None:
        edge[:4], edge[-4:], edge[:, :4], edge[:, -4:] = True, True, True, True
    while left.any():
        counts = np.bincount(((hue[left] + 180) // 10).astype(int) % 36, minlength=36)
        middle = counts.argmax() * 10 - 175.0
        here = left & (_apart(hue, middle) < 14)
        share = float(here.sum() / inside.sum())
        if share < _SMALLEST:
            break
        left &= ~(_apart(hue, middle) < 22)
        if edge.any() and (vivid[edge] & (_apart(hue[edge], middle) < 22)).mean() > 0.12:
            continue
        rows = np.nonzero(here)[0]
        found.append(Colour(as_hex((np.median(small[here], axis=0) * 255).round().astype(np.uint8)), round(share, 4), round(float(np.median(rows) / here.shape[0]), 2)))
    return sorted(found, key=lambda one: -one.share)


def told(figures: list[np.ndarray], names: list[str], picture: np.ndarray) -> dict[str, Any]:
    """What is kept with the picture, nothing when no colour is missing: that alone does not make it the same one. A figure without a name is called by its number."""
    gone = {name or str(number): colours for number, (name, figure) in enumerate(zip(names, figures), 1) if (colours := [one.hex for one in lost(figure, picture)])}
    return {"kept": {"text": "cast.not_all"}, "gone": gone} if gone else {}


def lost(figure: np.ndarray, picture: np.ndarray, cover: np.ndarray | None = None) -> list[Colour]:
    small = _small(picture)
    lab = oklab(small)
    if np.hypot(*lab[..., 1:].reshape(-1, 2).mean(0)) > _TINTED:
        return []
    chroma, hue = np.hypot(lab[..., 1], lab[..., 2]), np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
    gone = []
    for one in strong(figure, cover):
        its = oklab(np.array([[int(one.hex[place:place + 2], 16) / 255 for place in (1, 3, 5)]], np.float32))[0]
        there = (_apart(hue, np.degrees(np.arctan2(its[2], its[1]))) < _NEAR) & (chroma > _STILL * np.hypot(its[1], its[2]))
        if there.mean() < _ENOUGH:
            gone.append(one)
    return gone


def _apart(hue: np.ndarray, other: float) -> np.ndarray:
    return np.abs((hue - other + 180) % 360 - 180)


def _small(picture: np.ndarray) -> np.ndarray:
    whole = Image.fromarray((np.clip(picture, 0, 1) * 255).round().astype(np.uint8))
    whole.thumbnail((_SIDE, _SIDE), Image.Resampling.BOX)
    return np.asarray(whole, np.float32) / 255
