from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from scipy.ndimage import distance_transform_edt, find_objects, gaussian_filter, grey_closing, label

from .pixels import LUMA, as_coverage, as_picture, as_rgba, resize, same_size, unit, within
from .strokes import Traces, borders, dark_strokes

Reason = Literal["line missing", "new line", "moved", "redrawn"]
LIMIT = 0.35
WORK_SIDE = 1536
CLOSE, FAR = 1.0, 6.0
BINS = 6
DAYLIGHT, DARKEST = 0.6, 0.03
NEARBY = 40.0


@dataclass(frozen=True)
class Spot:
    """A damaged area; box is (left, top, right, bottom) in pixels."""

    box: tuple[int, int, int, int]
    reason: Reason
    severity: float


@dataclass(frozen=True)
class Drift:
    """score and map run from 0 (the drawing is intact) to 1 (another drawing)."""

    score: float
    map: np.ndarray
    worst: tuple[Spot, ...]

    @property
    def acceptable(self) -> bool:
        return self.score < LIMIT


def _ramp(value: np.ndarray, low: float, high: float) -> np.ndarray:
    t = np.clip((value - low) / (high - low), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _bins(traces: Traces) -> np.ndarray:
    return np.floor((traces.angle % np.pi) / np.pi * BINS).astype(int) % BINS


def _nearest(traces: Traces, wanted: np.ndarray, far: float) -> np.ndarray:
    bins = _bins(traces)
    result = np.full(traces.where.shape, far, np.float32)
    for index in range(BINS):
        near = np.isin(bins, [(index - 1) % BINS, index, (index + 1) % BINS]) & traces.where
        if near.any():
            chosen = wanted == index
            result[chosen] = distance_transform_edt(~near)[chosen]
    return result


def _spots(local: np.ndarray, lost: np.ndarray, moved: np.ndarray, added: np.ndarray, ratio: tuple[float, float],
           size: tuple[int, int]) -> tuple[Spot, ...]:
    labels, _ = label(local > 0.3)
    spots = []
    for index, window in enumerate(find_objects(labels), start=1):
        inside = labels[window] == index
        amounts = [float(layer[window][inside].sum()) for layer in (lost, moved, added)]
        total = sum(amounts)
        if total < 4.0:
            continue
        share = [amount / total for amount in amounts]
        reason: Reason
        if share[2] > 0.25 and share[0] + share[1] > 0.4 and share[0] > 0.15:
            reason = "redrawn"
        else:
            reason = ("line missing", "moved", "new line")[int(np.argmax(share))]
        rows, columns = window
        box = (int(columns.start / ratio[1]), int(rows.start / ratio[0]),
               min(size[1], int(np.ceil(columns.stop / ratio[1]))), min(size[0], int(np.ceil(rows.stop / ratio[0]))))
        spots.append((float(local[window][inside].max()) * np.sqrt(total), Spot(box, reason, float(local[window][inside].max()))))
    spots.sort(key=lambda item: -item[0])
    return tuple(spot for _, spot in spots[:8])


def _in_daylight(picture: np.ndarray, scale: float) -> np.ndarray:
    """A night picture brought up to where a line on it can be measured like any other. Slowly over the picture, so that no edge arises that was not there."""
    width = 2 * max(2, round(5 * scale)) + 1
    ground = gaussian_filter(grey_closing(picture @ LUMA, (width, width)), NEARBY * scale, mode="nearest")
    return picture * np.maximum(DAYLIGHT / np.maximum(ground, DARKEST), 1.0)[..., None]


def drift(original_lines: np.ndarray, result: np.ndarray) -> Drift:
    """Compare a drawing with a picture made from it.

    original_lines is RGBA line art or an HxW ink coverage on the same grid as result.
    """
    if np.ndim(original_lines) == 2:
        ink = as_coverage(original_lines, "original_lines")
    else:
        ink = as_rgba(original_lines, "original_lines")[..., 3]
    result = as_picture(result, "result")
    same_size(ink, result, "original_lines and result")
    full = ink.shape
    size = within(full, WORK_SIDE)
    ink, picture = resize(ink, size), resize(result, size)
    scale = unit(size)
    picture = _in_daylight(picture, scale)

    drawn = dark_strokes(1.0 - ink, scale, 0.3)
    painted = dark_strokes((picture @ LUMA + picture.min(axis=2)) / 2, scale, 0.02)
    border = borders(picture, scale, 0.025)
    beside = distance_transform_edt(~painted.where) <= 2.0 * scale + 0.5
    border = replace(border, where=border.where & ~beside)

    far = (FAR + 1) * scale
    drawn_bins = np.where(drawn.where, _bins(drawn), -1)
    gap = np.minimum(_nearest(painted, drawn_bins, far), np.maximum(_nearest(border, drawn_bins, far) - 1.5 * scale, 0.0))
    width = 2 * max(2, round(5 * scale)) + 1
    ground = grey_closing(picture @ LUMA, (width, width))
    visible = drawn.where * _ramp(ground, 0.12, 0.3) * np.minimum(drawn.contrast, 1.0)
    lost = visible * _ramp(gap, 0.8 * FAR * scale, FAR * scale)
    moved = visible * _ramp(gap, CLOSE * scale, 4.0 * scale) - lost
    moved = np.maximum(moved, 0.0)
    apart = distance_transform_edt(~(ink > 0.25))
    added = painted.where * _ramp(painted.contrast, 0.1, 0.3) * _ramp(apart - painted.half_width, scale, 4.0 * scale)

    spread = 14.0 * scale
    wrong = gaussian_filter((lost + moved + added).astype(np.float32), spread)
    known = gaussian_filter((visible + added).astype(np.float32), spread)
    one_line = 1 / (2 * np.sqrt(np.pi) * spread)
    fresh = gaussian_filter(added.astype(np.float32), spread)
    local = np.maximum(wrong / (known + 0.25 * one_line), fresh / (fresh + 0.4 * one_line))
    total = float((visible + added).sum())
    overall = float((lost + moved + added).sum()) / total if total > 0 else 0.0
    weight = np.sort(local.ravel())[-max(1, local.size // 500):]
    score = 1 - (1 - overall) * (1 - 0.8 * float(weight.mean()))
    inked = float((drawn.where * np.minimum(drawn.contrast, 1.0)).sum())
    if inked > 0:
        score = max(score, float(_ramp(1 - np.float64(visible.sum()) / inked, 0.5, 0.9)))
    ratio = (size[0] / full[0], size[1] / full[1])
    worst = _spots(local, lost, moved, added, ratio, full)
    return Drift(float(np.clip(score, 0, 1)), np.clip(resize(local, full), 0, 1), worst)
