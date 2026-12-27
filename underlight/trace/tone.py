from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .ridge import LUMA, Scale, smoothstep

LINE_DIRECTIONS = 32
SMALLEST_GROUP = 12


@dataclass(frozen=True)
class Spots:
    centres: np.ndarray
    pitch: np.ndarray
    mask: np.ndarray


def regular_spots(mask: np.ndarray, largest: float) -> Spots:
    """Round marks that repeat on an even grid."""
    nothing = Spots(np.empty((0, 2)), np.empty(0), np.zeros(mask.shape, bool))
    labels, count = ndi.label(mask)
    if count < SMALLEST_GROUP:
        return nothing
    boxes = ndi.find_objects(labels)
    tall = np.array([b[0].stop - b[0].start for b in boxes], float)
    broad = np.array([b[1].stop - b[1].start for b in boxes], float)
    area = np.bincount(labels.ravel(), minlength=count + 1)[1:].astype(float)
    longer, shorter = np.maximum(tall, broad), np.minimum(tall, broad)
    round_ = (longer <= largest) & (longer <= 1.6 * shorter + 1) & (area >= 0.5 * tall * broad)
    picked = np.flatnonzero(round_)
    if len(picked) < SMALLEST_GROUP:
        return nothing
    centres = np.array([[(b[0].start + b[0].stop - 1) / 2, (b[1].start + b[1].stop - 1) / 2]
                        for b in (boxes[i] for i in picked)])
    area = area[picked]
    distance, who = cKDTree(centres).query(centres, k=7)
    distance, who = distance[:, 1:], who[:, 1:]
    even = distance <= 1.45 * distance[:, :1] + 0.7
    alike = np.maximum(area[who], area[:, None]) <= 2.2 * np.minimum(area[who], area[:, None]) + 4
    good = (even & alike).sum(1) >= 3
    good &= distance[:, 0] <= 4 * np.sqrt(area) + 2
    for _ in range(2):
        good &= (good[who] & even & alike).sum(1) >= 2
    own = np.repeat(np.arange(len(good)), who.shape[1]).reshape(who.shape)
    link = even & alike & good[who] & good[:, None]
    graph = coo_matrix((np.ones(link.sum()), (own[link], who[link])), shape=(len(good), len(good)))
    group = connected_components(graph, directed=False)[1]
    good &= np.bincount(group)[group] >= SMALLEST_GROUP
    if not good.any():
        return nothing
    for step in np.unique(np.rint(distance[good, 0])):
        known = good & (np.rint(distance[:, 0]) == step)
        usual = np.median(area[known])
        good |= (abs(distance[:, 1] - step) <= 0.2 * step + 0.5) & (area >= 0.4 * usual) & (area <= 1.8 * usual)
    return Spots(centres[good], np.median(distance[good, :3], axis=1), np.isin(labels, picked[good] + 1))


@dataclass(frozen=True)
class Tone:
    """`spacing` is the dot pitch inside fine tone, 0 elsewhere; `large` marks big separate dots."""

    spacing: np.ndarray
    large: np.ndarray


def find_tone(ink: np.ndarray, scale: Scale) -> Tone:
    spacing = np.zeros(ink.shape, np.float32)
    large = np.zeros(ink.shape, bool)
    coarse = max(10.0, 20 * scale.unit)
    local = ndi.gaussian_filter(ink, 3 * scale.unit)
    views = [(ink > 0.5, True), (ink < 0.5, False),
             ((ink > local + 0.04) & (ink > 0.15), True), ((ink < local - 0.04) & (ink < 0.9), False)]
    for view, dark in views:
        spots = regular_spots(view, 40 * scale.unit)
        fine = spots.pitch <= coarse
        if dark and not fine.all():
            large |= spots.mask
        if not fine.any():
            continue
        at = np.rint(spots.centres[fine]).astype(int)
        seed = np.zeros(ink.shape, np.float32)
        seed[at[:, 0], at[:, 1]] = spots.pitch[fine]
        away, nearest = ndi.distance_transform_edt(seed == 0, return_indices=True)
        pitch = seed[nearest[0], nearest[1]]
        spacing = np.maximum(spacing, np.where(away <= 1.4 * pitch, pitch, 0))
    return Tone(spacing, large)


def longest_run(ink: np.ndarray, at: np.ndarray, step: float) -> np.ndarray:
    """Darkness along the best straight run of about three dot spacings through each of the flat positions `at`.

    A run counts only when it has no gap within one and a half spacings, which rules out rows of dots.
    Off-centre runs keep the ends of strokes; they still reach one spacing back,
    so half dots stuck to the side of a stroke do not count as its end.
    """
    reach, back = max(3, round(2.4 * step)), max(1, round(step))
    near, far = max(1, round(0.4 * step)), max(2, round(1.4 * step))
    middle, even = (reach + back) // 2, (near + far + 1) // 2
    stride = max(1, round((reach + back) / 12))
    windows = (((-middle, middle), (-even, even)), ((-back, reach), (-near, far)), ((-reach, back), (-far, near)))
    padded = np.pad(np.minimum(ink, 0.75) / 0.75, reach + 1, mode="edge")
    width = padded.shape[1]
    flat = padded.ravel()
    rows, cols = np.divmod(at, ink.shape[1])
    home = (rows + reach + 1) * width + cols + reach + 1
    best = np.zeros(len(at), np.float32)
    for k in range(LINE_DIRECTIONS):
        angle = np.pi * k / LINE_DIRECTIONS
        seen: dict[int, np.ndarray] = {}

        def sample(t: int) -> np.ndarray:
            if t not in seen:
                seen[t] = flat[home + round(t * np.sin(angle)) * width + round(t * np.cos(angle))]
            return seen[t]

        for (first, last), (start, stop) in windows:
            along = [t for t in range(-reach, reach + 1) if t % stride == 0 and first <= t <= last]
            score = np.mean([sample(t) for t in along], axis=0)
            for t in range(start, stop + 1):
                np.minimum(score, 1.45 * sample(t), out=score)
            np.maximum(best, score, out=best)
    return best


def drop_tone(rgb: np.ndarray, detail: float) -> np.ndarray:
    scale = Scale.of(rgb.shape)
    ink = 1 - rgb @ LUMA
    tone = find_tone(ink, scale)
    spacing = tone.spacing
    middle = 0.72 - 0.44 * detail
    line = smoothstep(ink, middle - 0.2, middle + 0.2).astype(np.float32)
    line[ndi.binary_dilation(tone.large, iterations=scale.px(2))] = 0
    toned = spacing > 0
    if not toned.any():
        return line
    stroke = np.zeros(ink.shape, bool)
    at = np.flatnonzero(toned & (ink > 0.4))
    rounded = np.exp2(np.rint(3 * np.log2(spacing.ravel()[at])) / 3)
    for step in np.unique(rounded):
        chosen = at[rounded == step]
        stroke.ravel()[chosen] = longest_run(ink, chosen, float(step)) > 0.9
    labels, _ = ndi.label(stroke | (~toned & (ink > 0.4)), structure=np.ones((3, 3)))
    size = np.bincount(labels.ravel())
    size[0] = 0
    stroke &= size[labels] >= np.maximum(3 * spacing, 6)
    stroke = ndi.binary_dilation(stroke, iterations=1)
    return np.where(toned & ~stroke, 0, line).astype(np.float32)
