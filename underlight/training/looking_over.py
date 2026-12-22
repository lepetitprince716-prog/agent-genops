from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MEASURES = ("light", "contrast", "colour", "detail", "plain")
_LEAST_SPREAD = {"light": 0.05, "contrast": 0.03, "colour": 0.05, "detail": 0.01, "plain": 0.1}
_FAR = 4.5
_FEW = 10
TOO_SMALL = 512
STRIP = 3.0


@dataclass(frozen=True)
class Finding:
    """`code` has the text `training.found.<code>`. `like` is the number of the other picture."""

    number: int
    code: str
    like: int = 0


def look_over(numbers: Sequence[int], sizes: Sequence[tuple[int, int]], changes: Sequence[Sequence[str]], traits: Sequence[dict]) -> list[Finding]:
    found = _twins(numbers, sizes, traits)
    for number, (width, height), changed, trait in zip(numbers, sizes, changes, traits):
        if min(width, height) < TOO_SMALL:
            found.append(Finding(number, "small"))
        if max(width, height) > STRIP * min(width, height):
            found.append(Finding(number, "strip"))
        if trait["measures"][5] > 0.06:
            found.append(Finding(number, "frame"))
        found += [Finding(number, change) for change in changed if change in ("first_frame", "see_through")]
    return sorted(found + _strangers(numbers, traits), key=lambda f: f.number)


def _twins(numbers: Sequence[int], sizes: Sequence[tuple[int, int]], traits: Sequence[dict]) -> list[Finding]:
    """The larger one of a pair stays unmarked; the other points at it."""
    if len(numbers) < 2:
        return []
    grey = np.array([t["grey"] for t in traits], dtype=np.float32)
    colours = np.array([t["colours"] for t in traits], dtype=np.float32)
    side = int(grey.shape[1] ** 0.5)
    turned = grey.reshape(-1, side, side)[:, :, ::-1].reshape(len(grey), -1)
    order = sorted(range(len(numbers)), key=lambda i: (-sizes[i][0] * sizes[i][1], i))
    found, marked = [], set()
    for place, i in enumerate(order):
        if i in marked:
            continue
        rest = [j for j in order[place + 1:] if j not in marked]
        if not rest:
            break
        far = np.abs(grey[rest] - grey[i]).mean(1)
        alike = (far < 6) & (_alike(grey[rest], grey[i]) > 0.985) & (np.abs(colours[rest] - colours[i]).mean(1) < 9)
        mirrored = (np.abs(turned[rest] - grey[i]).mean(1) < 6) & (_alike(turned[rest], grey[i]) > 0.985) & ~alike
        for j, same, flipped, distance in zip(rest, alike, mirrored, far):
            if same or flipped:
                marked.add(j)
                code = "mirror" if flipped else "copy" if distance < 1.2 else "near_copy"
                found.append(Finding(numbers[j], code, numbers[i]))
    return found


def _alike(many: np.ndarray, one: np.ndarray) -> np.ndarray:
    many, one = many - many.mean(1, keepdims=True), one - one.mean()
    return (many @ one + 1) / (np.sqrt((many**2).sum(1) * (one**2).sum()) + 1)


def _strangers(numbers: Sequence[int], traits: Sequence[dict]) -> list[Finding]:
    """Pictures far from the rest in one measure, told by the measure that sets them apart most."""
    if len(numbers) < _FEW:
        return []
    measures = np.array([t["measures"][:5] for t in traits], dtype=np.float32)
    middle = np.median(measures, 0)
    spread = np.maximum(np.median(np.abs(measures - middle), 0) * 1.48, [_LEAST_SPREAD[name] for name in MEASURES])
    away = (measures - middle) / spread
    most = np.abs(away).argmax(1)
    return [Finding(number, f"{'more' if away[i, m] > 0 else 'less'}_{MEASURES[m]}") for i, (number, m) in enumerate(zip(numbers, most)) if abs(away[i, m]) > _FAR]


def nearest(trait: dict, traits: Sequence[dict]) -> tuple[int, float]:
    """Which of `traits` this picture is closest to, and how alike they are from 0 to 1."""
    grey = np.array([t["grey"] for t in traits], dtype=np.float32)
    alike = _alike(grey, np.array(trait["grey"], dtype=np.float32))
    best = int(alike.argmax())
    return best, float(alike[best])
