"""From a picture a model drew anew, take over as much as was allowed, and say what became of the old one."""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil
from typing import Any, Literal, get_args

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

from .. import keep

May = Literal["what changed", "light and colour", "everything"]
MAY = get_args(May)
_ALL_OF_IT = 0.95
_ANEW = 0.75
_MUCH = 0.3
_A_LITTLE = 0.0002
_EDGE = 0.012
_BORDER = 0.02
_CALM = 0.06
_FITTED = 768
_LEAST = 16
_LONG = 8
_RIM = 16
_KEPT = ("stayed", "in_another_light", "in_part", "drawn_anew")
_INSIDE = 0.08


@dataclass(frozen=True)
class Taken:
    picture: np.ndarray
    moved: keep.Moved


def take_over(old: np.ndarray, new: np.ndarray, may: May) -> Taken:
    """Both are red, green and blue from 0 to 1 and of one size. Where nothing is taken over the old numbers stand exactly as they were."""
    often = ceil(_LEAST / min(old.shape[:2]))
    if often > 1:
        return _by_several(old, new, may, often)
    new, made_up = _in_place(old, new)
    if may == "light and colour":
        picture = keep.carry_light(old, new)
    elif may == "what changed":
        picture = _what_changed(old, new, made_up)
    else:
        picture = new
    return Taken(picture, keep.moved(old, picture))


def _by_several(old: np.ndarray, new: np.ndarray, may: May, often: int) -> Taken:
    """Too few pixels to compare anything, so each of them stands for several."""
    taken, every = take_over(*(picture.repeat(often, 0).repeat(often, 1) for picture in (old, new)), may), np.s_[::often, ::often]
    return Taken(taken.picture[every], replace(taken.moved, redrawn=taken.moved.redrawn[every], recoloured=taken.moved.recoloured[every]))


def _in_place(old: np.ndarray, new: np.ndarray) -> tuple[np.ndarray, tuple[float, float]]:
    """A model moves the whole picture by a few pixels. It is moved back, unless too much of an edge would have to be made up; and how wide that edge is, above and beside. A long strip is measured in its middle."""
    height, width = old.shape[:2]
    high, wide = min(height, _LONG * width), min(width, _LONG * height)
    middle = np.s_[(height - high) // 2 : (height + high) // 2, (width - wide) // 2 : (width + wide) // 2]
    less = max(1.0, max(high, wide) / _FITTED)
    small = [_sized(picture[middle], round(wide / less), round(high / less)) for picture in (old, new)]
    fit = keep.align(*small)
    fit = replace(fit, dx=fit.dx * less, dy=fit.dy * less)
    off = max(abs(fit.dx) / width, abs(fit.dy) / height) + abs(fit.scale - 1) / 2
    if not fit.trusted or not 0.0003 < off < _BORDER:
        return new, (0.0, 0.0)
    return keep.settle(new, fit, (height, width)), tuple(abs(by) + abs(fit.scale - 1) / 2 * side for by, side in ((fit.dy, height), (fit.dx, width)))


def _what_changed(old: np.ndarray, new: np.ndarray, made_up: tuple[float, float]) -> np.ndarray:
    moved = keep.moved(old, new)
    changed = np.maximum(moved.redrawn, moved.recoloured) > 0.5
    if any(made_up):
        parts, _ = label(changed)
        above, beside = (min(ceil(edge) + _RIM, side // 4) for edge, side in zip(made_up, changed.shape))
        inner = np.unique(parts[above:-above, beside:-beside])
        changed &= np.isin(parts, inner[inner > 0])
    if changed.mean() > _ALL_OF_IT:
        return new
    if not changed.any():
        return old
    edge = max(4.0, _EDGE * max(changed.shape))
    share = np.clip(1 - (distance_transform_edt(~changed) - edge / 2) / edge, 0, 1)
    share = (share * share * (3 - 2 * share))[..., None].astype(np.float32)
    return np.where(share > 0, old + (np.clip(new + _shade(old, new, ~changed, edge), 0, 1) - old) * share, old)


def _shade(old: np.ndarray, new: np.ndarray, calm: np.ndarray, edge: float) -> np.ndarray:
    """The model's own slight shade, seen where nothing changed and carried into where something did."""
    apart = old - new
    known = (calm & (np.abs(apart).max(2) < _CALM)).astype(np.float32)
    if known.mean() < 0.02:
        return np.zeros_like(new)
    step = max(1, max(known.shape) // 320)
    small = lambda field: field[::step, ::step]
    weight, values = small(known), small(apart * known[..., None])
    near, far = 2 * edge / step, 12 * edge / step
    whole = values.sum((0, 1)) / weight.sum()
    wide = gaussian_filter(weight, far)[..., None]
    field = (gaussian_filter(values, (far, far, 0)) + 0.01 * whole) / (wide + 0.01)
    close = gaussian_filter(weight, near)[..., None]
    field = (gaussian_filter(values, (near, near, 0)) + 0.1 * field) / (close + 0.1)
    return _sized(field, known.shape[1], known.shape[0])


def _sized(picture: np.ndarray, width: int, height: int) -> np.ndarray:
    if picture.shape[:2] == (height, width):
        return picture
    return np.stack([np.asarray(Image.fromarray(picture[..., one].astype(np.float32)).resize((width, height), Image.Resampling.HAMMING)) for one in range(3)], 2)


def told(moved: keep.Moved, faces: list[keep.Box] | None = None) -> dict[str, Any]:
    """Plain words, as a text with facts, about what stayed and what did not. The faces of the old picture are told of first of all, because that is where people look."""
    said = _said(moved)
    if not faces or said["text"] == "change.nothing":
        return said
    kept = [_kept(moved, face) for face in faces]
    worst = max(kept, key=_KEPT.index)
    one = "face" if len(faces) == 1 else "faces"
    if len({*kept}) > 1 and worst in _KEPT[2:]:
        face = {"text": "change.faces.some", "count": sum(how in _KEPT[2:] for how in kept), "all": len(faces)}
    else:
        face = {"text": f"change.{one}.{worst}"}
    return {"text": "change.and_faces", "said": said, "face": face}


def _kept(moved: keep.Moved, face: keep.Box) -> str:
    left, top, right, bottom = face
    across, down = (right - left) * _INSIDE, (bottom - top) * _INSIDE
    redrawn, recoloured = moved.within((left + across, top + down, right - across, bottom - down))
    if redrawn > 0.5:
        return "drawn_anew"
    if recoloured > 0.3:
        return "in_part" if redrawn > 0.12 else "in_another_light"
    return "in_part" if max(redrawn, recoloured / 2) > 0.03 else "stayed"


def _said(moved: keep.Moved) -> dict[str, Any]:
    redrawn, recoloured = float((moved.redrawn > 0.5).mean()), float((moved.recoloured > 0.5).mean())
    if not moved.changed:
        return {"text": "change.nothing"}
    if redrawn > _ANEW:
        return {"text": "change.all_of_it"}
    if recoloured > 0.5:
        return {"text": "change.here_and_shade", "where": _where(moved.places)} if moved.places else {"text": "change.shade_of_all"}
    return {"text": "change.here" if redrawn > _A_LITTLE else "change.shade", "where": _where(moved.changed)}


def _where(places: tuple[keep.Place, ...]) -> dict[str, Any]:
    first, *more = places
    if first.share > _MUCH:
        return {"text": "change.where.much"}
    second = next((place for place in more if place.share > first.share / 3 and _name(place) != _name(first)), None)
    return {"text": "change.where.two", "one": {"text": _name(first)}, "other": {"text": _name(second)}} if second else {"text": _name(first)}


def _name(place: keep.Place) -> str:
    left, top, right, bottom = place.box
    across = ("left", "middle", "right")[min(int((left + right) / 2 * 3), 2)]
    down = ("top", "middle", "bottom")[min(int((top + bottom) / 2 * 3), 2)]
    return f"change.where.{down}_{across}"
