"""Where a thing ends, and its colours without what lies behind it."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_dilation, binary_fill_holes, distance_transform_edt, gaussian_filter, grey_closing, label

from .matting import solved

_SURE = 0.96
_LINE = 9


def width(shape: tuple[int, ...]) -> float:
    """What is one pixel in a picture of about a megapixel."""
    return max(1.0, max(shape[:2]) / 1216)


def closed(cover: np.ndarray, colours: np.ndarray) -> np.ndarray:
    """In a drawing on blank paper the network takes the lines alone. What they enclose belongs to the thing."""
    solid = cover > 0.5
    whole = binary_fill_holes(solid)
    if whole.sum() < 1.6 * max(solid.sum(), 1) or np.percentile(distance_transform_edt(solid)[solid], 98) > _LINE * width(cover.shape):
        return cover
    paper = np.median(colours[~whole], 0) if (~whole).any() else np.ones(3)
    inside = whole & (np.abs(colours - paper).max(-1) < 0.06)
    return np.where(whole, 1.0, cover).astype(np.float32) if inside[whole].mean() > 0.3 else cover


def beside(cover: np.ndarray, reach: float) -> np.ndarray:
    """The thing and the band around it where traces of it may lie."""
    return (distance_transform_edt(cover <= 0.5) <= _wide(cover, reach)) | (cover >= 0.1)


def _wide(cover: np.ndarray, reach: float) -> np.ndarray:
    """The band along the outline, wider where the network saw hair."""
    soft = gaussian_filter(((cover > 0.08) & (cover < 0.92)).astype(np.float32), reach * 2)
    return reach * (1 + 4 * np.clip((soft - 0.12) / 0.25, 0, 1))


def sharpened(cover: np.ndarray, colours: np.ndarray, behind: np.ndarray, reach: float) -> np.ndarray:
    """The cover once more, pixel by pixel along the outline, now that one knows what lies behind.

    `behind` is the picture without the thing. The band that is asked is `reach` pixels wide on both sides, and wider where the network saw hair.
    """
    wide = _wide(cover, reach)
    solid = cover > 0.5
    thing = (distance_transform_edt(solid) > wide) & (cover > 0.9)
    known = thing | ~beside(cover, reach)
    front = _near_colours(colours, np.where(thing, 1, 0).astype(np.float32), reach * 2)
    away = front - behind
    apart = np.sqrt((away**2).sum(-1))
    said = ((colours - behind) * away).sum(-1) / np.maximum(apart**2, 1e-6)
    fits = np.abs(colours - (behind + np.clip(said, 0, 1)[..., None] * away)).max(-1)
    trust = np.clip((apart - 0.12) / 0.3, 0, 1) * np.clip(1 - fits / 0.12, 0, 1)
    guess = np.where(known, thing, cover + (np.clip(said, 0, 1) - cover) * trust).astype(np.float32)
    return solved(colours, known, guess, np.where(known, 0, 0.002 + 0.05 * trust))


def with_its_line(cover: np.ndarray, colours: np.ndarray, reach: int) -> np.ndarray:
    """A drawn line belongs to the thing it goes round, to its outer side."""
    light = colours.mean(-1)
    size = 2 * reach + 1
    line = np.clip((grey_closing(light, (size, size)) - light - 0.10) / 0.18, 0, 1)
    solid = cover > 0.5
    near = binary_dilation(solid, iterations=reach) & ~solid
    drawn = near & (line > 0.3)
    parts, _ = label(drawn | solid, np.ones((3, 3)))
    touching = np.isin(parts, np.unique(parts[solid])) & drawn
    # A line that leads away from the thing is the picture's own; one that goes round is as long as the outline beside it.
    return np.where(touching, np.maximum(cover, line), cover).astype(np.float32)


def colours_of(colours: np.ndarray, cover: np.ndarray, behind: np.ndarray, reach: float) -> np.ndarray:
    """What the thing itself is coloured like where it is see-through. After Forte 2021, blur fusion."""
    front, ground = colours, behind
    for sigma in (reach * 4, reach):
        front = _blurred(colours, cover, sigma)
        rest = colours - cover[..., None] * front - (1 - cover[..., None]) * ground
        front = np.clip(front + cover[..., None] * rest, 0, 1)
    return np.where(cover[..., None] > 0.995, colours, front).astype(np.float32)


def _near_colours(colours: np.ndarray, cover: np.ndarray, sigma: float) -> np.ndarray:
    return _blurred(colours, np.where(cover > _SURE, 1.0, 1e-4 * cover), sigma)


def _blurred(colours: np.ndarray, weight: np.ndarray, sigma: float) -> np.ndarray:
    weight = weight[..., None].astype(np.float32) + 1e-6
    far = gaussian_filter(colours * weight, (sigma * 6, sigma * 6, 0)) / gaussian_filter(weight, (sigma * 6, sigma * 6, 0))
    share = gaussian_filter(weight, (sigma, sigma, 0))
    near = gaussian_filter(colours * weight, (sigma, sigma, 0)) / share
    sure = np.clip(share / 0.05, 0, 1)
    return far + (near - far) * sure
