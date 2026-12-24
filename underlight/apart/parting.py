"""One thing lifted off a picture: its layer, and the picture that stays behind."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_dilation, binary_erosion, distance_transform_edt, gaussian_filter

from ..circle import stretched
from . import edges, stack
from .things import Found, Network, around

_THIN = 0.012
_DETAIL = 0.035
_DEEP = 0.75
_TINT = 0.08


def laid(picture: np.ndarray, found: list[Found], holes: list[np.ndarray], painted: list[np.ndarray], network: Network) -> tuple[np.ndarray, list[np.ndarray]]:
    """The ground and the sheet of every thing, in the order of `found`, as bytes. `painted` is the picture without each thing and what stood before it."""
    picture = np.clip(picture, 0, 1)
    rest, lifted = picture, []
    for number, (one, place, behind) in enumerate(zip(found, holes, painted, strict=True)):
        cover = one.cover
        hidden = place & np.any([other.cover > 0.5 for other in found[:number]], 0) if number else np.zeros(cover.shape, bool)
        if hidden.any():
            cover = whole(rest, cover, hidden, network)
        # The place that was painted also holds what stood in front. Nothing there is this thing's edge or shadow.
        own = place & hole(cover)
        ink, share, rest = parted(rest, np.where(own[..., None], behind, rest), cover, own)
        lifted.append((ink, share))
    base, sheets = stack.exact(np.rint(picture * 255).astype(np.uint8), rest, lifted[::-1])
    return base, sheets[::-1]


def parted(picture: np.ndarray, filled: np.ndarray, cover: np.ndarray, hole: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """`lifted`, reckoned only where the thing and its hole are. The picture everywhere else is not looked at."""
    rows, columns = np.flatnonzero(hole.any(1)), np.flatnonzero(hole.any(0))
    more = round(24 * edges.width(cover.shape))
    piece = slice(max(0, rows[0] - more), rows[-1] + 1 + more), slice(max(0, columns[0] - more), columns[-1] + 1 + more)
    ink, share, rest = lifted(picture[piece], filled[piece], cover[piece], hole[piece], edges.width(cover.shape))
    result = np.zeros_like(picture), np.zeros_like(cover), picture.copy()
    for all_of_it, part in zip(result, (ink, share, rest)):
        all_of_it[piece] = part
    return result


def ground(picture: np.ndarray, filled: np.ndarray, beside: np.ndarray, unit: float) -> np.ndarray:
    """What was painted in, brought to the colours that lie around the thing, so that it meets them without a step.

    `beside` is the thing with everything so close to it that a trace of it may be there.
    """
    ring = ~beside & binary_dilation(beside, iterations=max(3, round(4 * unit)))
    if not ring.any():
        return filled
    step = stretched((picture - filled) * ring[..., None], ring)
    return np.where(beside[..., None], np.clip(filled + step, 0, 1), picture).astype(np.float32)


def shadow(picture: np.ndarray, filled: np.ndarray, cover: np.ndarray, hole: np.ndarray, unit: float) -> np.ndarray:
    """How much of the light the thing takes from what lies around it. Smooth, and nothing where the painter kept the shadow.

    A shadow takes the same share of red, green and blue. Ground of another colour is no shadow."""
    size = 3 * unit
    around = (hole & (cover < _THIN)).astype(np.float32)
    share = gaussian_filter(around, size)
    each = np.stack([gaussian_filter((picture[..., one] + 0.02) * around, size) / np.maximum(gaussian_filter((filled[..., one] + 0.02) * around, size), 1e-4) for one in range(3)], -1)
    apart = each.max(-1) - each.min(-1)
    dark = np.clip(1 - each.mean(-1), 0, _DEEP) * (share > 0.02) * np.clip(1.5 - apart / _TINT, 0, 1)
    inner = np.clip(gaussian_filter(binary_erosion(hole, iterations=max(1, round(size))).astype(np.float32), size) * 1.6 - 0.3, 0, 1)
    dark *= np.clip((dark - 0.03) / 0.07, 0, 1) * inner
    return (dark * (cover < _THIN)).astype(np.float32)


def lifted(picture: np.ndarray, filled: np.ndarray, cover: np.ndarray, hole: np.ndarray, unit: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Colours and cover of the thing with its shadow, and the ground without both. All in shares of one. `unit` is what a pixel is in a picture of a megapixel."""
    reach = 3 * unit
    cover = edges.with_its_line(cover, picture, max(2, round(reach)))
    beside = edges.beside(cover, reach)
    behind = ground(picture, filled, beside, unit)
    cover = edges.sharpened(cover, picture, behind, reach)
    colours = edges.colours_of(picture, cover, behind, reach)
    share = cover[..., None]
    # Under a solid pixel the picture says nothing about the ground, so there it stays as it was painted.
    off = (picture - share * colours - (1 - share) * behind) / np.maximum(1 - share, 0.2)
    behind = np.where(beside[..., None], np.clip(behind + np.clip(off, -_DETAIL, _DETAIL), 0, 1), picture)
    # What still differs is a trace of the thing: a line, a hair, a rim the network overlooked.
    trace = np.abs(picture - (share * colours + (1 - share) * behind)).max(-1)
    more = np.minimum(1, 1.6 * np.abs(picture - behind).max(-1))
    cover = np.where((trace > 2 / 255) & beside, np.maximum(cover, more), cover)
    cover = np.where(cover < _THIN, 0, np.where(cover > 1 - _THIN, 1, cover))
    share = cover[..., None]
    colours = np.where(share > 0, np.clip((picture - (1 - share) * behind) / np.maximum(share, _THIN), 0, 1), colours)
    dark = shadow(picture, filled, cover, hole, unit) * ~beside
    behind = np.where((dark > 0)[..., None], np.clip(picture / np.maximum(1 - dark, 0.2)[..., None], 0, 1), behind)
    colours = np.where((dark > 0)[..., None], 0, colours)
    return colours.astype(np.float32), np.maximum(cover, dark).astype(np.float32), behind.astype(np.float32)


def hole(cover: np.ndarray) -> np.ndarray:
    """The place to paint anew once the thing is gone: all of it with its edge, and the ground where its shadow falls."""
    solid = cover > 0.1
    rows, columns = np.flatnonzero(solid.any(1)), np.flatnonzero(solid.any(0))
    large = max(rows[-1] - rows[0], columns[-1] - columns[0]) + 1
    around = max(12 * edges.width(cover.shape), 0.025 * large)
    return distance_transform_edt(~solid) <= around


def whole(rest: np.ndarray, cover: np.ndarray, hidden: np.ndarray, network: Network) -> np.ndarray:
    """The cover of a thing once what stood before it is gone. Only what was hidden is looked at anew."""
    seen = around(rest, (cover > 0.5) | hidden, network)
    return np.where(hidden, seen, cover).astype(np.float32)
