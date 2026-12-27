"""The things of a picture: which there are, how far each reaches, and what stands before what."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import binary_closing, distance_transform_edt, label

from . import edges

MOST = 8
RULE = 1
"""Counts up when the same picture gives other things than before, so that what was kept is found anew."""
_BY_ITSELF = 5
_SMALLEST = 0.004
_INSIDE = 0.55
_AROUND = 0.12

Network = Callable[[np.ndarray], np.ndarray]


@dataclass(frozen=True)
class Thing:
    """What somebody wants to have on a layer of its own. `mark` is a file with a drawn mark. `by_itself` says that it stood out without anybody pointing at it."""

    name: str = ""
    box: tuple[float, float, float, float] | None = None
    mark: str = ""
    by_itself: bool = False

    def told(self) -> dict[str, Any]:
        box = {"box": [round(side, 4) for side in self.box]} if self.box else {}
        return {**({"name": self.name} if self.name else {}), **box, **({"mark": self.mark} if self.mark else {}), **({"by_itself": True} if self.by_itself else {})}


@dataclass(frozen=True)
class Found:
    thing: Thing
    cover: np.ndarray


def read(given: Any) -> list[Thing]:
    """Things as somebody wrote them. Raises ValueError with what is wrong."""
    if isinstance(given, str):
        given = json.loads(given) if given.strip() else []
    if not isinstance(given, list):
        raise ValueError("things are a list")
    return [_read(one) for one in given[:MOST]]


def _read(one: Any) -> Thing:
    if not isinstance(one, dict):
        raise ValueError("a thing has a name and a box or a mark")
    box, mark = one.get("box"), str(one.get("mark") or "")
    if box is not None and (not isinstance(box, (list, tuple)) or len(box) != 4 or not all(isinstance(side, (int, float)) and 0 <= side <= 1 for side in box) or box[0] >= box[2] or box[1] >= box[3]):
        raise ValueError("box is left, top, right, bottom, shares of the picture from 0 to 1")
    if box is None and not mark:
        raise ValueError("a thing has a box or a mark")
    return Thing(" ".join(str(one.get("name") or "").split())[:60], tuple(float(side) for side in box) if box else None, mark, one.get("by_itself") is True)


def written(things: list[Thing]) -> str:
    return json.dumps([thing.told() for thing in things], ensure_ascii=False)


def find(picture: np.ndarray, wanted: list[tuple[Thing, np.ndarray | None]], network: Network, depth: np.ndarray | None) -> list[Found]:
    """From the front to the back. `wanted` are things and the places somebody marked for them; without any, what stands out by itself."""
    alone: list[Found] | None = None
    if not wanted or any(thing.by_itself for thing, _ in wanted):
        alone = _by_themselves(picture, network)
    if not wanted:
        found = alone or []
    else:
        found = []
        for thing, area in wanted:
            its = _same(thing, alone) if thing.by_itself and alone else None
            cover = its.cover if its else around(picture, _place(thing, area, picture.shape), network, drawn=area is not None)
            if cover.max() > 0.5:
                found.append(Found(replace(thing, box=thing.box or _bounds(cover)), cover))
    return in_order(found, depth)


def around(picture: np.ndarray, place: np.ndarray, network: Network, drawn: bool = False) -> np.ndarray:
    """The cover of the thing somebody circled or framed. The network looks at that piece of the picture alone.

    Where it sees nothing, a shape that was `drawn` is taken as it is, and a box holds nothing.
    """
    height, width = place.shape
    left, top, right, bottom = _reach(place)
    more = round(_AROUND * max(right - left, bottom - top)) + 8
    rows, columns = slice(max(0, top - more), min(height, bottom + more)), slice(max(0, left - more), min(width, right + more))
    piece = picture[rows, columns]
    seen = edges.closed(network(piece), piece)
    inside = place[rows, columns]
    near = distance_transform_edt(~inside) <= 0.06 * max(right - left, bottom - top)
    parts, count = label(seen > 0.5, np.ones((3, 3)))
    sizes, within = np.bincount(parts.ravel(), minlength=count + 1), np.bincount(parts[inside], minlength=count + 1)
    hers = within / np.maximum(sizes, 1) >= _INSIDE
    hers[0] = False
    whole = hers[parts]
    # What goes on beyond the mark is something else that touches it.
    partly = (within > 0.02 * inside.sum()) & ~hers
    partly[0] = False
    taken = whole | partly[parts] & near
    if taken.sum() < 0.12 * inside.sum():
        if not drawn:
            return np.zeros(place.shape, np.float32)
        taken, seen = inside, inside.astype(np.float32)
    soft = distance_transform_edt(~taken) <= 4 * edges.width(picture.shape)
    cover = np.zeros(place.shape, np.float32)
    cover[rows, columns] = np.where(soft & (near | ~partly.any()), seen, 0)
    return cover


def in_order(found: list[Found], depth: np.ndarray | None) -> list[Found]:
    """What stands before what. A thing that lies inside the outline of another is seen whole, so it is the one in front."""
    solid = [one.cover > 0.5 for one in found]
    far = [_far(one, depth) for one in solid]
    order: list[int] = []
    for number in sorted(range(len(found)), key=lambda number: far[number]):
        before = next((at for at, other in enumerate(order) if _lies_in(solid[number], solid[other])), len(order))
        order.insert(before, number)
    return [found[number] for number in order]


def holes(found: list[Found], wider: Callable[[np.ndarray], np.ndarray]) -> list[np.ndarray]:
    """For every thing the place to paint anew once it is gone, with all that stood before it and touched it: they are gone by then."""
    grown = [wider(one.cover) for one in found]
    result = []
    for number, hole in enumerate(grown):
        together, rest = hole.copy(), list(range(number))
        while touching := [other for other in rest if (grown[other] & together).any()]:
            for other in touching:
                together |= grown[other]
                rest.remove(other)
        result.append(together)
    return result


def _by_themselves(picture: np.ndarray, network: Network) -> list[Found]:
    cover = edges.closed(network(picture), picture)
    joined = binary_closing(np.pad(cover > 0.5, 8), iterations=max(1, round(3 * edges.width(picture.shape))))[8:-8, 8:-8]
    parts, count = label(joined, np.ones((3, 3)))
    sizes = np.bincount(parts.ravel(), minlength=count + 1)
    sizes[0] = 0
    chosen = [number for number in np.argsort(-sizes)[:_BY_ITSELF] if sizes[number] >= max(_SMALLEST * parts.size, 0.02 * sizes.max(), 1)]
    if not chosen:
        return []
    nearest = distance_transform_edt(~np.isin(parts, chosen), return_distances=False, return_indices=True)
    owner = parts[tuple(nearest)]
    close = distance_transform_edt(~np.isin(parts, chosen)) <= 8 * edges.width(picture.shape)
    result = []
    for number in chosen:
        its = np.where((owner == number) & close, cover, 0).astype(np.float32)
        result.append(Found(Thing(box=_bounds(its), by_itself=True), its))
    return result


def _same(thing: Thing, alone: list[Found]) -> Found | None:
    def alike(one: Found) -> float:
        left, top, right, bottom = (pick(a, b) for pick, a, b in zip((max, max, min, min), thing.box, one.thing.box))
        shared = max(0, right - left) * max(0, bottom - top)
        return shared / (_size(thing.box) + _size(one.thing.box) - shared)

    best = max(alone, key=alike, default=None)
    return best if best and thing.box and alike(best) > 0.6 else None


def _size(box: tuple[float, float, float, float]) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def _place(thing: Thing, area: np.ndarray | None, shape: tuple[int, ...]) -> np.ndarray:
    height, width = shape[:2]
    if area is not None:
        if area.shape == (height, width):
            return area
        return np.asarray(Image.fromarray(area).resize((width, height), Image.Resampling.NEAREST))
    left, top, right, bottom = thing.box
    place = np.zeros((height, width), bool)
    place[int(top * height) : max(int(top * height) + 1, round(bottom * height)), int(left * width) : max(int(left * width) + 1, round(right * width))] = True
    return place


def _reach(area: np.ndarray) -> tuple[int, int, int, int]:
    rows, columns = np.flatnonzero(area.any(1)), np.flatnonzero(area.any(0))
    return int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1


def _bounds(cover: np.ndarray) -> tuple[float, float, float, float]:
    height, width = cover.shape
    left, top, right, bottom = _reach(cover > 0.5)
    return round(left / width, 4), round(top / height, 4), round(right / width, 4), round(bottom / height, 4)


def _far(solid: np.ndarray, depth: np.ndarray | None) -> float:
    """How far away a thing is. Without depth, what reaches down further is nearer, as on any floor."""
    if depth is None:
        return -float(np.flatnonzero(solid.any(1))[-1])
    fitted = np.asarray(Image.fromarray(depth.astype(np.float32)).resize(solid.shape[::-1], Image.Resampling.BILINEAR))
    return float(np.median(fitted[solid]))


def _lies_in(one: np.ndarray, other: np.ndarray) -> bool:
    shared, size = (one & other).sum(), one.sum()
    return shared > 0.6 * size and size < 0.8 * other.sum()
