"""A drawing's areas and the colour of each: what a person touches, an AI numbers, and the PSD holds."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from .colour import oklab
from .graph import compact, pairs, root
from .opening import Line, opened, parted
from .painting import paint
from .regions import regions
from .splitting import split

WORK_SIDE = 1600
_SPECK = 40
_EYE = 14
_NEAR = 0.09
"""In OKLab: two tones of one colour, not two colours."""


@dataclass(frozen=True)
class Areas:
    """`labels` counts from 1 and may be smaller than the drawing. `colours[n]` belongs to area n; colours[0] is not used."""

    labels: np.ndarray
    colours: np.ndarray

    @property
    def shares(self) -> np.ndarray:
        return np.bincount(self.labels.ravel(), minlength=len(self.colours)) / self.labels.size

    def picture(self, shape: tuple[int, int] | None = None) -> np.ndarray:
        labels = self.labels if shape is None else enlarged(self.labels, shape)
        return (self.colours.astype(np.float32) / 255)[labels]

    def chart(self) -> list[str]:
        """Every colour once, the one that covers most first."""
        shares = self.shares
        total: dict[str, float] = {}
        for number in range(1, len(self.colours)):
            name = as_hex(self.colours[number])
            total[name] = total.get(name, 0) + float(shares[number])
        return sorted(total, key=lambda name: -total[name])

    def tidy(self) -> Areas:
        """Numbered from 1 without gaps, the largest first."""
        labels = compact(self.labels)
        size = np.bincount(labels.ravel())
        order = np.argsort(-size[1:], kind="stable") + 1
        rank = np.zeros(len(size), np.int32)
        rank[order] = np.arange(1, len(order) + 1)
        labels = rank[labels]
        colours = np.zeros((len(order) + 1, 3), np.uint8)
        colours[labels.ravel()] = self.colours[self.labels.ravel()]
        return Areas(labels, colours)

    def changed(self, colours: Mapping[str, str]) -> Areas:
        """New colours by the number of an area, or by the colour that all areas of it now have. A single area goes before its colour."""
        fresh = self.colours.copy()
        for old, new in colours.items():
            if old.startswith("#"):
                fresh[(self.colours == of_hex(old)).all(1)] = of_hex(new)
        for number, new in colours.items():
            if not number.startswith("#"):
                if not 1 <= int(number) < len(fresh):
                    raise KeyError(number)
                fresh[int(number)] = of_hex(new)
        return replace(self, colours=fresh)

    def nearing(self, colours: Sequence[str]) -> Areas:
        """Every area that comes near one of these colours takes exactly that one. The rest, such as skin the other picture has none of, stays as it is."""
        if not colours:
            return self
        wanted = np.stack([of_hex(name) for name in colours])
        away = np.linalg.norm(_seen(self.colours)[:, None] - _seen(wanted)[None], axis=2)
        return replace(self, colours=np.where((away.min(1) < _NEAR)[:, None], wanted[away.argmin(1)], self.colours).astype(np.uint8))

    def divided(self, cover: np.ndarray, lines: Sequence[Line]) -> Areas:
        """Divided along lines that close an open outline. New areas are numbered on and begin with the colour they had."""
        labels, came = parted(self.labels, _strong(cover), lines)
        return Areas(labels, np.concatenate([self.colours, self.colours[list(came.values())]])) if came else self


def _seen(colours: np.ndarray) -> np.ndarray:
    return oklab(colours[None].astype(np.float32) / 255)[0]


def as_hex(colour: np.ndarray) -> str:
    return "#%02x%02x%02x" % tuple(int(value) for value in colour)


def of_hex(name: str) -> np.ndarray:
    return np.array([int(name[place:place + 2], 16) for place in (1, 3, 5)], np.uint8)


def work_shape(shape: tuple[int, ...]) -> tuple[int, int]:
    share = min(1.0, WORK_SIDE / max(shape[:2]))
    return max(16, round(shape[0] * share)), max(16, round(shape[1] * share))


def find_areas(marks: np.ndarray, guide: np.ndarray | None = None, palette: np.ndarray | None = None, gap: float | None = None) -> Areas:
    """The areas between the lines of `marks` (RGBA), white, or coloured as `guide` is and divided where its colours meet."""
    shape = work_shape(marks.shape)
    cover = _strong(_sized(marks[..., 3], shape))
    unit = max(float(np.sqrt(shape[0] * shape[1])) / 1024, 0.5)
    labels = regions(cover, gap)
    if guide is None:
        if gap is None:
            labels = opened(labels, cover, unit)
        return Areas(_without_specks(labels, cover, 4 * _SPECK * unit**2, None), np.full((labels.max() + 1, 3), 255, np.uint8)).tidy()
    guide = np.stack([_sized(guide[..., channel], shape) for channel in range(3)], -1)
    flat = paint(split(labels, guide, cover), guide, palette, lines=cover)
    return _by_colour(np.rint(flat * 255).astype(np.uint8), cover, unit)


def enlarged(labels: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Labels in the drawing's own size. Of the four nearest points the label with the most weight wins, so slanted edges stay smooth."""
    if labels.shape == shape:
        return labels
    out = np.empty(shape, labels.dtype)
    x = ((np.arange(shape[1]) + 0.5) * labels.shape[1] / shape[1] - 0.5).clip(0, labels.shape[1] - 1)
    left = np.floor(x).astype(int)
    right, across = np.minimum(left + 1, labels.shape[1] - 1), (x - left).astype(np.float32)
    rows = ((np.arange(shape[0]) + 0.5) * labels.shape[0] / shape[0] - 0.5).clip(0, labels.shape[0] - 1)
    for start in range(0, shape[0], 256):
        y = rows[start:start + 256]
        top = np.floor(y).astype(int)
        bottom, down = np.minimum(top + 1, labels.shape[0] - 1), (y - top).astype(np.float32)[:, None]
        near = [labels[top][:, left], labels[top][:, right], labels[bottom][:, left], labels[bottom][:, right]]
        weight = [(1 - down) * (1 - across), (1 - down) * across, down * (1 - across), down * across]
        best, most = near[0], np.zeros(near[0].shape, np.float32)
        for own in near:
            votes = sum(share * (other == own) for other, share in zip(near, weight))
            best, most = np.where(votes > most, own, best), np.maximum(votes, most)
        out[start:start + len(y)] = best
    return out


def _sized(plane: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    if plane.shape == shape:
        return plane
    return np.asarray(Image.fromarray(np.ascontiguousarray(plane, np.float32)).resize(shape[::-1], Image.Resampling.HAMMING), np.float32).clip(0, 1)


def _strong(cover: np.ndarray) -> np.ndarray:
    """Pale pencil closes an area just as ink does."""
    drawn = cover[cover > 0.08]
    if not drawn.size:
        return cover
    return np.clip(cover / max(float(np.percentile(drawn, 92)), 0.15), 0, 1)


def _by_colour(flat: np.ndarray, cover: np.ndarray, unit: float) -> Areas:
    code = flat.astype(np.int32) @ np.array([65536, 256, 1])
    labels = _patches(code)
    colours = np.zeros((labels.max() + 1, 3), np.uint8)
    colours[labels.ravel()] = flat.reshape(-1, 3)
    labels = _without_specks(labels, cover, _SPECK * unit**2, colours)
    return Areas(labels, colours).tidy()


def _patches(code: np.ndarray) -> np.ndarray:
    _, kind = np.unique(code, return_inverse=True)
    kind = kind.reshape(code.shape)
    labels = np.zeros(code.shape, np.int32)
    last = 0
    for number in range(int(kind.max()) + 1):
        found, count = ndi.label(kind == number)
        labels[found > 0] = found[found > 0] + last
        last += count
    return labels


def _without_specks(labels: np.ndarray, cover: np.ndarray, smallest: float, colours: np.ndarray | None) -> np.ndarray:
    """Small areas take the colour of the neighbour they share most with, smallest first. A small spot of a colour of its own, such as an eye, stays."""
    count = int(labels.max()) + 1
    seen = np.bincount(labels.ravel(), 1 - cover.ravel(), count)
    low, high, bond = pairs(labels, 1.05 - cover, np.add)
    around: list[dict[int, float]] = [{} for _ in range(count)]
    for a, b, strength in zip(low.tolist(), high.tolist(), bond.tolist()):
        around[a][b] = around[b][a] = strength
    parent = list(range(count))
    vivid = np.ptp(colours.astype(int), axis=1) if colours is not None else None
    for speck in np.argsort(seen, kind="stable").tolist():
        if seen[speck] >= smallest:
            break
        if not around[speck] or parent[speck] != speck:
            continue
        if vivid is not None and seen[speck] > smallest * _EYE / _SPECK and all(np.abs(colours[speck].astype(int) - colours[root(parent, other)]).max() > 90 for other in around[speck]):
            continue
        ties: dict[int, float] = {}
        for other, strength in around[speck].items():
            if (home := root(parent, other)) != speck:
                ties[home] = ties.get(home, 0.0) + strength
        if not ties:
            continue
        home = max(ties, key=ties.__getitem__)
        parent[speck] = home
        seen[home] += seen[speck]
        for other, strength in ties.items():
            if other != home:
                around[home][other] = around[home].get(other, 0.0) + strength
    return np.array([root(parent, number) for number in range(count)], np.int32)[labels]
