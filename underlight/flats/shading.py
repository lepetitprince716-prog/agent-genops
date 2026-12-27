from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .aligning import moved, offset
from .checks import coverage, picture, scale

_QUIET = 2.0 / 255
# Screen over an almost full channel needs a glaring layer value for an invisible change.
_HEADROOM = 0.04


@dataclass(frozen=True)
class Shade:
    """``shadow`` multiplies (white is no change), ``light`` screens (black is no change)."""

    shadow: np.ndarray
    light: np.ndarray


def shade(coloured: np.ndarray, flat: np.ndarray, lines: np.ndarray) -> Shade:
    """Read the shadow and light layers that turn the flats back into the coloured picture."""
    coloured = picture(coloured, "coloured")
    shape = coloured.shape[:2]
    flat = picture(flat, "flat", shape)
    lines = coverage(lines, "lines", shape)
    size = scale(shape)
    kinds = _kinds(flat)
    clean = _refill(coloured, flat, kinds, _spoiled(coloured, flat, kinds, lines, size), size)

    change = clean - flat
    calm = ndimage.gaussian_filter(change, (2 * size, 2 * size, 0))
    loud = np.maximum(np.abs(calm), np.abs(change) / 3).max(2, keepdims=True)
    fade = np.clip(loud / _QUIET - 1, 0, 1)
    clean = flat + change * fade

    shadow = np.where(clean < flat, clean / np.maximum(flat, 1e-6), 1.0)
    light = np.where(clean > flat, (clean - flat) / np.maximum(1 - flat, _HEADROOM), 0.0)
    return Shade(shadow.clip(0, 1).astype(np.float32), light.clip(0, 1).astype(np.float32))


def stack(flat: np.ndarray, shade: Shade, lines_rgba: np.ndarray) -> np.ndarray:
    """Composite flats, shadow (Multiply), light (Screen) and lines (Normal), bottom to top."""
    flat = picture(flat, "flat")
    shape = flat.shape[:2]
    shadow = picture(shade.shadow, "shadow", shape)
    light = picture(shade.light, "light", shape)
    lines_rgba = picture(lines_rgba, "lines_rgba", shape, channels=4)
    body = 1 - (1 - flat * shadow) * (1 - light)
    alpha = lines_rgba[..., 3:]
    return (body * (1 - alpha) + lines_rgba[..., :3] * alpha).astype(np.float32)


def _kinds(flat: np.ndarray) -> np.ndarray:
    code = np.rint(flat * 1023).astype(np.int64) @ np.array([1 << 20, 1 << 10, 1])
    return np.unique(code, return_inverse=True)[1].reshape(code.shape).astype(np.int32)


def _spoiled(
    coloured: np.ndarray, flat: np.ndarray, kinds: np.ndarray, lines: np.ndarray, size: float
) -> np.ndarray:
    """Pixels whose colour shows ink or the neighbouring colour instead of their own surface."""
    halo = 2 * int(round(1.0 * size)) + 1
    ink = ndimage.maximum_filter(lines, halo) > 0.12
    if not ink.any():
        return ink
    dy, dx = offset(lines > 0.5, coloured)
    drawn = moved(lines, dy, dx)
    ink |= ndimage.maximum_filter(drawn, halo) > 0.12

    reach = 4.0 * max(size, 0.75)
    tone = coloured.mean(2)
    span = 2 * int(round(5 * size)) + 3
    groove = ndimage.grey_closing(tone, (span, span)) - tone
    away = ndimage.distance_transform_edt(drawn <= 0.3)
    ink |= (away <= _halo(groove, away, 2 * reach)) & (groove > 0.012)

    edge = np.zeros(kinds.shape, bool)
    edge[:, 1:] |= kinds[:, 1:] != kinds[:, :-1]
    edge[1:] |= kinds[1:] != kinds[:-1]
    edge[:, :-1] |= edge[:, 1:]
    edge[:-1] |= edge[1:]
    if not edge.any():
        return ink
    reach += float(np.hypot(dy, dx))
    band = np.flatnonzero(ndimage.distance_transform_edt(~edge).ravel() <= reach + 1)
    bleed = np.zeros(band.size, bool)
    own = kinds.ravel()[band]
    height, width = kinds.shape
    y, x = np.divmod(band, width)
    here, base = coloured.reshape(-1, 3)[band], flat.reshape(-1, 3)[band]
    for radius in (reach * 0.5, reach + 1):
        for angle in np.arange(8) * np.pi / 4:
            ny = np.rint(y + radius * np.sin(angle)).astype(int).clip(0, height - 1)
            nx = np.rint(x + radius * np.cos(angle)).astype(int).clip(0, width - 1)
            pull = flat[ny, nx] - base
            strength = (pull**2).sum(1)
            along = ((here - base) * pull).sum(1) / np.maximum(strength, 1e-6)
            bleed |= (kinds[ny, nx] != own) & (strength > 1e-3) & (along > 0.2)
    ink.ravel()[band[bleed]] = True
    return ink


def _halo(groove: np.ndarray, away: np.ndarray, limit: float) -> int:
    """How far from its lines the picture still looks darkened by them."""
    ring = np.ceil(away).astype(np.int32)
    furthest = int(np.ceil(limit))
    ring = np.minimum(ring, furthest + 1).ravel()
    level = np.bincount(ring, groove.ravel(), furthest + 2) / np.maximum(np.bincount(ring, minlength=furthest + 2), 1)
    quiet = level[1:] < level[furthest + 1] + 0.008
    return min(furthest, 2 + int(quiet.argmax()))


def _refill(
    coloured: np.ndarray, flat: np.ndarray, kinds: np.ndarray, spoiled: np.ndarray, size: float
) -> np.ndarray:
    """Continue each surface under the spoiled pixels from its own clean pixels."""
    coarse, fine = max(1, round(2 * size)), max(1, round(size))
    margin = coarse
    padded = np.pad(coloured, ((margin, margin), (margin, margin), (0, 0))).reshape(-1, 3)
    kind = np.pad(kinds, margin, constant_values=-1).ravel()
    known = np.pad(~spoiled, margin).ravel()
    width = coloured.shape[1] + 2 * margin
    straight, slanted = (1, -1, width, -width), (width + 1, width - 1, 1 - width, -1 - width)
    everything = np.flatnonzero(~known & (kind >= 0))

    edge = everything[
        np.logical_or.reduce([known[everything + offset] for offset in (*straight, *slanted)])
    ]
    for _ in range(int(60 * size) + 20):
        total = np.zeros((edge.size, 3), np.float32)
        votes = np.zeros(edge.size, np.float32)
        for offsets, share in ((straight, 1.0), (slanted, 0.7)):
            for offset in offsets:
                other = edge + offset
                weight = (known[other] & (kind[other] == kind[edge])) * np.float32(share)
                total += padded[other] * weight[:, None]
                votes += weight
        ready = votes > 0
        fresh = edge[ready]
        if not fresh.size:
            break
        padded[fresh] = total[ready] / votes[ready, None]
        known[fresh] = True
        ahead = np.concatenate([fresh + offset for offset in (*straight, *slanted)])
        ahead = ahead[~known[ahead] & (kind[ahead] >= 0)]
        edge = np.unique(ahead)

    lost = everything[~known[everything]]
    ground = np.pad(flat, ((margin, margin), (margin, margin), (0, 0))).reshape(-1, 3)
    padded[lost] = ground[lost]

    own = kind[everything]
    for step in (coarse, coarse, fine, fine, 1):
        for offsets in (straight, slanted):
            total = padded[everything]
            votes = np.ones(everything.size, np.float32)
            for offset in offsets:
                other = everything + offset * step
                same = (kind[other] == own).astype(np.float32)
                total += padded[other] * same[:, None]
                votes += same
            padded[everything] = total / votes[:, None]
    full = padded.reshape(coloured.shape[0] + 2 * margin, width, 3)
    return full[margin:-margin, margin:-margin]
