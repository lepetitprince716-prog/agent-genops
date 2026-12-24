"""How far the paper grows at a time: every ring keeps enough of what is there in view for the next piece to go on from it."""
from __future__ import annotations

from dataclasses import dataclass

from ..circle import GRID, Box

WIDEST = 0.75
"""The widest ring in which nothing came twice."""
PIXELS = 2**20
"""The size the model draws best."""
_SOFT = 0.87
"""A ring drawn smaller than this for its place on the paper is gone over once more in full size."""
LONGEST_VIEW = 2.2
"""Longer than this for its height, a view leaves out what lies far from the new paper."""
_AS_IT_IS = (0.6, 1.3)


@dataclass(frozen=True)
class View:
    """What the model sees at once, in pixels of the paper, and the size it draws it in. It may reach a few pixels past the paper."""

    box: Box
    across: int
    down: int

    @property
    def scale(self) -> float:
        return self.across / self.box.width


@dataclass(frozen=True)
class Plan:
    """Everything that is drawn: each ring with the picture before it, then what goes over it in full size."""

    rings: list[tuple[Box, View]]
    tiles: list[Box]


def plan(old: Box, whole: Box, share: float = WIDEST, pixels: int = PIXELS) -> Plan:
    bounds = [old, *grown(old, whole, share)]
    views = [seen(before, after, pixels, share) for before, after in zip(bounds, bounds[1:])]
    soft = min(view.scale for view in views) < _SOFT
    return Plan([*zip(bounds, views)], tiles(old, whole, round(pixels**0.5 / GRID) * GRID) if soft else [])


def grown(old: Box, whole: Box, share: float) -> list[Box]:
    """The picture after each ring. No ring is more new than `share` of what is there after it, and all of them are about alike."""
    count, far = 1, old
    while (far := _further(far, whole, share)) != whole:
        count += 1
    low, high = 0.0, share
    for _ in range(24):
        middle = (low + high) / 2
        low, high = (low, middle) if _reaches(old, whole, middle, count) else (middle, high)
    found = [old]
    while found[-1] != whole:
        found.append(whole if len(found) == count else _further(found[-1], whole, high))
    return found[1:]


def _reaches(box: Box, whole: Box, share: float, count: int) -> bool:
    for _ in range(count):
        box = _further(box, whole, share)
    return box == whole


def _further(box: Box, whole: Box, share: float) -> Box:
    left, top, right, bottom = box.left - whole.left, box.top - whole.top, whole.right - box.right, whole.bottom - box.bottom
    area = box.width * box.height / (1 - share)

    def at(part: float) -> tuple[float, float]:
        return box.width + (left + right) * part, box.height + (top + bottom) * part

    if at(1)[0] * at(1)[1] <= area:
        return whole
    low, high = 0.0, 1.0
    for _ in range(40):
        middle = (low + high) / 2
        wide, tall = at(middle)
        low, high = (middle, high) if wide * tall <= area else (low, middle)
    step = [min(side, max(1, round(side * low))) for side in (left, top, right, bottom)]
    return Box(box.left - step[0], box.top - step[1], box.right + step[2], box.bottom + step[3])


def seen(before: Box, after: Box, pixels: int, share: float = WIDEST) -> View:
    """The view for one ring: all of the picture, or for a long one the end where the paper grew. About as large as the model likes, it is taken pixel for pixel."""
    box = _near(before, after, share)
    scale = (pixels / (box.width * box.height)) ** 0.5
    scale = 1.0 if _AS_IT_IS[0] <= 1 / scale**2 <= _AS_IT_IS[1] else scale
    across, down = (-(-side * scale // GRID) * GRID for side in (box.width, box.height))
    return View(Box(box.left, box.top, box.left + round(across / scale), box.top + round(down / scale)), int(across), int(down))


def _near(before: Box, after: Box, share: float) -> Box:
    left, top, right, bottom = after.left, after.top, after.right, after.bottom
    grew = (before.left - left, before.top - top, right - before.right, bottom - before.bottom)
    across, down = grew[0] + grew[2], grew[1] + grew[3]
    most_wide, most_high = round(max(after.height * LONGEST_VIEW, across / share)), round(max(after.width * LONGEST_VIEW, down / share))
    if after.width > most_wide and not (down or grew[0] and grew[2]):
        left, right = (max(left, right - most_wide), right) if grew[2] else (left, left + most_wide)
    elif after.height > most_high and not (across or grew[1] and grew[3]):
        top, bottom = (max(top, bottom - most_high), bottom) if grew[3] else (top, top + most_high)
    return Box(left, top, right, bottom)


def tiles(old: Box, whole: Box, side: int) -> list[Box]:
    """Pieces of the new paper in the size of the model, nearest to the old picture first. Neighbours overlap by a quarter, and each sees some of what is finished."""
    def starts(low: int, high: int) -> list[int]:
        count = max(1, -(-(high - low - side // 4) // (side * 3 // 4)))
        return [low + round((max(high - low - side, 0)) * place / max(count - 1, 1)) for place in range(count)]

    found = [Box(x, y, min(x + side, whole.right), min(y + side, whole.bottom)) for y in starts(whole.top, whole.bottom) for x in starts(whole.left, whole.right)]
    new = [box for box in found if box.left < old.left or box.top < old.top or box.right > old.right or box.bottom > old.bottom]

    def far(box: Box) -> float:
        across = max(old.left - box.right, box.left - old.right, 0)
        down = max(old.top - box.bottom, box.top - old.bottom, 0)
        return across**2 + down**2 + abs(box.left + box.right - old.left - old.right) / 1e4

    return sorted(new, key=far)
