from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter, grey_closing, label, median

from .pixels import LUMA, as_picture, as_rgba, same_size, unit
from .thinning import centreline

REACH = 7.0
STROKE = 0.035


@dataclass(frozen=True)
class Kept:
    under: np.ndarray
    merged: np.ndarray


def _solid_lines(coverage: np.ndarray) -> np.ndarray:
    grain = float(np.median(coverage))
    clear = np.clip((coverage - grain) / max(1.0 - grain, 0.05), 0.0, 1.0)
    smooth = gaussian_filter(clear, 0.6)
    labels, count = label(smooth > 0.2, structure=np.ones((3, 3)))
    if count == 0:
        return np.zeros(coverage.shape, bool)
    peak = np.zeros(count + 1, np.float32)
    np.maximum.at(peak, labels.ravel(), smooth.ravel())
    size = np.bincount(labels.ravel(), minlength=count + 1)
    strong = (peak > 0.45) & (size >= 6)
    strong[0] = False
    return strong[labels]


def _repainted(coloured: np.ndarray, near: np.ndarray, width: int, thickness: float) -> np.ndarray:
    luma = coloured @ LUMA
    dark = grey_closing(luma, (width, width)) - luma > STROKE
    touched = dark & near
    if not touched.any():
        return touched
    return dark & (distance_transform_edt(~touched) <= thickness)


def _roomy(places: np.ndarray, shape: tuple[int, int], smallest: float) -> np.ndarray:
    mask = np.zeros(shape, bool)
    mask.ravel()[places] = True
    owner = label(mask)[0].ravel()[places]
    return places[np.bincount(owner)[owner] >= smallest] if places.size else places


def _brightest_half(colours: np.ndarray, places: np.ndarray, shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    mask = np.zeros(shape, bool)
    mask.ravel()[places] = True
    labels, count = label(mask)
    owner = labels.ravel()[places]
    luma = colours[places] @ LUMA
    middle = median(luma, owner, np.arange(1, count + 1))
    bright = luma >= np.asarray(middle)[owner - 1]
    amount = np.bincount(owner[bright], minlength=count + 1)
    mean = np.stack([np.bincount(owner[bright], colours[places[bright], c], count + 1) for c in range(3)], axis=1)
    return places[bright], (mean[owner[bright]] / amount[owner[bright]][:, None]).astype(np.float32)


def _pour(coloured: np.ndarray, hole: np.ndarray, ink: np.ndarray, covered: np.ndarray, wall: np.ndarray,
          farthest: int) -> np.ndarray:
    height, width = hole.shape
    colours = np.pad(coloured, ((1, 1), (1, 1), (0, 0))).reshape(-1, 3)
    known = np.pad(~hole & ~wall, 1).ravel()
    fenced = np.pad(wall, 1).ravel()
    inky = np.pad(ink, 1).ravel()
    hidden = np.pad(covered, 1).ravel()
    ring = np.array([-(width + 2), -1, 1, width + 2])

    def flood(waiting: np.ndarray, rounds: int) -> np.ndarray:
        for _ in range(rounds):
            beside = waiting[:, None] + ring
            counts = known[beside]
            total = counts.sum(axis=1)
            ready = total > 0
            if not ready.any():
                break
            chosen = waiting[ready]
            colours[chosen] = (colours[beside[ready]] * counts[ready][..., None]).sum(axis=1) / total[ready][:, None]
            known[chosen] = True
            waiting = waiting[~ready]
        return waiting

    everything = height + width
    open_hole = np.flatnonzero(np.pad(hole & ~wall, 1).ravel())
    left = flood(open_hole, farthest)
    known[left[~inky[left]]] = True
    left = flood(left[inky[left]], farthest)
    seen = _roomy(left[~hidden[left]], (height + 2, width + 2), 12 * unit(hole.shape) ** 2)
    if seen.size:
        seeds, paint = _brightest_half(colours, seen, (height + 2, width + 2))
        colours[seeds], known[seeds] = paint, True
        left = flood(left[~known[left]], everything)
    beside = open_hole[:, None] + ring
    share = (known[beside] & ~fenced[beside]).astype(np.float32)
    share /= np.maximum(share.sum(axis=1, keepdims=True), 1.0)
    alone = share.sum(axis=1) == 0
    for _ in range(6):
        around = np.einsum("nkc,nk->nc", colours[beside], share)
        around[alone] = colours[open_hole[alone]]
        colours[open_hole] = 0.5 * colours[open_hole] + 0.5 * around
    flood(np.concatenate([left, np.flatnonzero(fenced)]), everything)
    return colours.reshape(height + 2, width + 2, 3)[1:-1, 1:-1]


def keep_lines(lines_rgba: np.ndarray, coloured: np.ndarray) -> Kept:
    lines = as_rgba(lines_rgba, "lines_rgba")
    coloured = as_picture(coloured, "coloured")
    same_size(lines, coloured, "lines_rgba and coloured")
    scale = unit(coloured.shape)
    solid = _solid_lines(lines[..., 3])
    under = coloured
    if solid.any() and not solid.all():
        reach = max(2.0, REACH * scale)
        spine = centreline(solid)
        thickness = float(np.clip(solid.sum() / max(1, spine.sum()), 1.0, 8.0 * scale + 1))
        away = distance_transform_edt(~solid)
        width = 2 * round(1.1 * thickness + 0.5 * scale + 1) + 1
        strokes = _repainted(coloured, away <= reach, width, thickness)
        between = np.zeros(solid.shape, bool)
        beside = strokes & ~solid
        if beside.any():
            bridge = 2.0 * scale + 0.5
            between = (away <= bridge) & (distance_transform_edt(~beside) <= bridge)
        ink = strokes | solid
        hole = binary_dilation(ink | between, iterations=max(1, round(scale)))
        under = np.clip(_pour(coloured, hole, ink, solid, spine, round(9 * scale) + 2), 0.0, 1.0)
    cover = lines[..., 3:]
    return Kept(under=under, merged=under * (1 - cover) + lines[..., :3] * cover)
