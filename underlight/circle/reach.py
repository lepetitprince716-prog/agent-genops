"""How far a change went. The mark says what is meant; an edit model says where that ends, and this finds it."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.cluster.vq import kmeans2
from scipy.ndimage import binary_erosion, binary_fill_holes, binary_opening, distance_transform_edt, gaussian_filter, label

from . import area, meeting

_WORKING_SIDE = 1024
_SURE, _LIKELY = 0.11, 0.05
_SMOOTH = 2.0
_KINDS = 8
_AS_USUAL, _MAIN, _SAME_TINT = 0.5, 0.1, 0.05
_FARTHEST = 2.0
_CUT_SHORT = 0.02
_ALL_OF_IT = 0.6
_SHARP = 2.0
_THIN = 4


@dataclass(frozen=True)
class Reach:
    """`share` is how much of the new piece counts at every pixel. `beyond`: how much changed outside the mark, as a share of the mark.
    `everything`: the model drew the whole view anew, so the mark alone counts. `goes_on`: the thing reaches farther than it could be followed. `nothing`: the place looks as it did."""

    share: np.ndarray
    beyond: float = 0.0
    everything: bool = False
    goes_on: bool = False
    nothing: bool = False

    def told(self) -> dict[str, object]:
        if self.nothing:
            return {"text": "circle.reach.nothing"}
        percent = round(self.beyond * 100)
        if self.everything or self.goes_on:
            return {"text": "circle.reach.everything" if self.everything else "circle.reach.goes_on"}
        return {"text": "circle.reach.beyond", "percent": percent} if percent else {"text": "circle.reach.inside"}


def found(old: np.ndarray, new: np.ndarray, marked: np.ndarray, kept: np.ndarray, edge: float, goes_on: tuple[bool, bool, bool, bool] = (False,) * 4) -> Reach:
    """What really changed and is meant by the mark, to its own edge. `kept` stays as it is, whatever the model did there.

    `goes_on` says for the left, top, right and bottom of the view whether the picture goes on there: a change that runs that far has to fade out.
    """
    edge = max(edge, 1)
    height, width = marked.shape
    scale = min(1.0, _WORKING_SIDE / max(height, width))
    if scale < 1:
        across, down = round(width * scale), round(height * scale)
        small = [np.stack([_sized(one[..., c], across, down) for c in range(3)], 2) for one in (old, new)]
        reach = found(*small, *(_sized(one.astype(np.float32), across, down) > 0.5 for one in (marked, kept)), max(edge * scale, 1), goes_on)
        return Reach(np.where(kept, 0, _sized(reach.share, width, height)).astype(np.float32), reach.beyond, reach.everything, reach.goes_on, reach.nothing)

    alone = area.soft(marked, edge)
    changed = _changed(old, new + meeting.settled(old, new, alone))
    if (outside := ~marked & ~kept).any() and changed[outside].mean() > _ALL_OF_IT:
        return Reach(alone, everything=True)
    meant = changed & _meant(old, new, changed, marked)
    parts, _ = label(meant & ~kept, np.ones((3, 3)))
    touching = np.unique(parts[marked])
    whole = binary_fill_holes(np.isin(parts, touching[touching > 0]))
    if not whole.any():
        return Reach(alone, nothing=True)
    away = distance_transform_edt(~whole)
    share = _eased(1 - away / (edge + 1))
    share = np.where(changed & ~whole, _eased(1 - away / _SHARP), share)
    box = area.bounds(marked)
    farthest = _FARTHEST * max(box.width, box.height)
    followed = _eased((farthest - distance_transform_edt(~marked)) / edge) * _inside(marked.shape, goes_on, edge)
    left_behind = (whole & ~marked & (followed < 0.5)).sum() / whole.sum()
    share = share * followed
    share = np.where(kept, 0, share * _eased(distance_transform_edt(~kept) / _SHARP) if kept.any() else share)
    return Reach(share.astype(np.float32), float((whole & ~marked & ~kept).sum() / marked.sum()), goes_on=bool(left_behind > _CUT_SHORT))


def _changed(old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Blurred before it is measured, because a model redraws every grain and leaf a little differently, and that is no change."""
    apart = np.abs(gaussian_filter(new - old, (_SMOOTH, _SMOOTH, 0))).max(2)
    parts, _ = label(apart > _LIKELY, np.ones((3, 3)))
    sure = np.unique(parts[apart > _SURE])
    return binary_opening(np.isin(parts, sure[sure > 0]), iterations=1)


def _meant(old: np.ndarray, new: np.ndarray, changed: np.ndarray, marked: np.ndarray) -> np.ndarray:
    """An edit model often changes a neighbour as well: the trousers with the jumper. Such a change only brushes the mark.

    Changed pixels are sorted into kinds by what they were together with what they became. A kind counts when about as much
    of it lies inside the mark as is usual for what changed there, so that a small mark on a large jumper is enough,
    or when it was of the same tint before, or is now: the folds of the jumper in the shadow, a new apple that stands half outside the mark.
    A thin rest beside it is only the border, where the colours mix, and goes with it.
    """
    inside = marked[changed]
    if inside.sum() < _KINDS * 8:
        return changed
    both = gaussian_filter(np.concatenate([old, new], 2), (_SMOOTH, _SMOOTH, 0))[changed].astype(np.float64)
    middles, kinds = kmeans2(both, _KINDS, minit="++", seed=0)
    within = np.bincount(kinds, inside, _KINDS)
    every = np.maximum(np.bincount(kinds, minlength=_KINDS), 1)
    usual = (within / every * within).sum() / within.sum()
    counts = within / every > _AS_USUAL * usual
    main = counts & (within / within.sum() > _MAIN)
    for colours in (middles[:, :3], middles[:, 3:]):
        tints = (colours + 0.02) / (colours + 0.02).sum(1, keepdims=True)
        counts = counts | (np.linalg.norm(tints[:, None] - tints[None, main], axis=2).min(1, initial=1) < _SAME_TINT)
    votes, all_votes = np.zeros(changed.shape, np.float32), changed.astype(np.float32)
    votes[changed] = counts[kinds]
    beside = changed & (gaussian_filter(votes, _SMOOTH) <= 0.5 * gaussian_filter(all_votes, _SMOOTH))
    core = binary_erosion(beside, iterations=_THIN)
    return changed & ~(beside & (distance_transform_edt(~core) <= _THIN * 1.5) if core.any() else np.zeros_like(changed))


def _inside(shape: tuple[int, int], goes_on: tuple[bool, bool, bool, bool], edge: float) -> np.ndarray:
    height, width = shape
    down, across = np.mgrid[:height, :width]
    from_edge = [distance for distance, on in zip((across, down, width - 1 - across, height - 1 - down), goes_on) if on]
    return _eased(np.minimum.reduce(from_edge) / edge) if from_edge else np.ones(shape)


def _eased(share: np.ndarray) -> np.ndarray:
    share = np.clip(share, 0, 1)
    return share * share * (3 - 2 * share)


def _sized(field: np.ndarray, width: int, height: int) -> np.ndarray:
    return np.asarray(Image.fromarray(field.astype(np.float32)).resize((width, height), Image.Resampling.BILINEAR))
