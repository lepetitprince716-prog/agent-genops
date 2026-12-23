"""Skin that a model gave another shade on the way gets its own back: measured on both pictures, moved through a soft mask."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter1d

from .moved import Box

_EDGE = 12
_ENOUGH = 40
_CALM = 0.5
_ROUNDS = 3
_LOCAL = 0.12
_LEAST = 6.0
_NEARLY = 3
_SAME = (25, 14, 14)
_ODD = 7.0
_CLOSE = (5, 3, 4)
_FLAT = 0.75
_MIDDLE = (20, 30, 40, 50, 60, 70, 80)
_FROM_LINEAR = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32) / np.array([[0.9505], [1], [1.089]], np.float32)
_TO_LINEAR = np.linalg.inv(_FROM_LINEAR)


@dataclass(frozen=True)
class Shift:
    """What became of the skin of one face or hand: lightness and the two colours of Lab before, and how far the new picture had moved them."""

    part: str
    box: Box
    was: np.ndarray
    by: np.ndarray
    seen: int
    where: tuple[slice, slice]
    skin: np.ndarray
    all_of_it: np.ndarray
    tones: np.ndarray | None
    pale: tuple[float, float]
    """The lightness of its lightest places in the new picture, and the least colour it has there. Whatever is lighter and has less colour is no skin: teeth, the white of an eye."""


@dataclass(frozen=True)
class Skin:
    picture: np.ndarray
    moved: tuple[Shift, ...]


def skin_back(old: np.ndarray, new: np.ndarray, places: Iterable[tuple[str, Box]], most: float = 16.0, beside: bool = False) -> Skin:
    """Both are red, green and blue from 0 to 1 and of one size. `places` are the faces and hands of the old picture, as
    shares of it. Only what differs between the two is touched. A shift larger than `most` was asked for and stays.
    `beside` says that something was asked for on the skin, a blush or mud: then the skin that moved least tells what the model did by itself."""
    height, width = old.shape[:2]
    changed = (np.abs(new - old) > _CALM / 255).any(2)
    moved: list[Shift] = []
    known: list[np.ndarray] = []
    places = sorted(places, key=lambda one: one[0] != "face")
    for part, box in places:
        rows, columns = _around(box, width, height)
        its = changed[rows, columns]
        if its.sum() < _ENOUGH:
            continue
        before, after = lab(old[rows, columns]), lab(new[rows, columns])
        inside = _inside(box, width, height, rows, columns)
        tone = _tone(before, inside, part, known)
        if tone is None:
            continue
        skin = its & _near(before, tone, 34, 14) & _near(after, tone, 42, 28)
        core = skin & inside
        for _, other in places:
            skin &= other == box or ~_inside(other, width, height, rows, columns, 2)
        all_of_it = skin
        if core.sum() >= max(_ENOUGH, 0.01 * inside.sum()):
            skin = core
        if skin.sum() < max(_ENOUGH, 0.004 * its.size):
            continue
        tones = _tones(before[inside & _near(before, tone, 34, 14)])
        by = _least(before[skin], after[skin]) if beside else _apart(before[skin], after[skin], tones)
        same = skin & (np.abs(after - before - by) < (_CLOSE if beside else _SAME)).all(2)
        if beside or same.sum() > skin.sum() / 2:
            closer = _apart(before[same], after[same], tones)
            if np.abs(closer - by).max() < _NEARLY:
                skin, by = same, closer
        all_of_it = (all_of_it | skin) & (np.abs(after - before - by) < _SAME).all(2)
        its_new = before[skin] + by
        pale = float(np.percentile(its_new[:, 0], 90)), float(np.percentile(np.hypot(its_new[:, 1], its_new[:, 2]), 10))
        moved.append(Shift(part, box, np.median(before[skin], 0), by, int(skin.sum()), (rows, columns), skin, all_of_it, tones, pale))
    moving = [one for one in moved if one.by.any() and abs(one.by[0]) <= most and np.hypot(*one.by[1:]) <= 1.5 * most]
    if not moving:
        return Skin(new, tuple(moved))
    area = tuple(slice(min(one.where[side].start for one in moving), max(one.where[side].stop for one in moving)) for side in (0, 1))
    fades = np.clip(distance_transform_edt(changed)[area] / _EDGE, 0, 1)
    skins = [fades * (1 - _white(lab(new[area]), one)) for one in moving]
    picture, still = new, [one.by for one in moving]
    for once in range(_ROUNDS):
        picture = _shifted(None if beside or once == _ROUNDS - 1 else old, picture, area, skins, moving, still)
        still = [left(old, picture, one) for one in moving]
    return Skin(picture, tuple(moved))


def _shifted(old: np.ndarray | None, picture: np.ndarray, area: tuple[slice, slice], skins: list[np.ndarray], moving: list[Shift], by: list[np.ndarray]) -> np.ndarray:
    """All places at once: where a hand touches a face, each pixel takes from both as much as it is near to them. With `old` the shift may differ from cheek to chin."""
    height, width = picture.shape[:2]
    rows, columns = area
    colours = lab(picture[area])
    whole, field, share = (np.zeros((*colours.shape[:2], wide), np.float32) for wide in (1, 3, 1))
    for one, its, skin in zip(moving, by, skins):
        now = one.was + its
        light = colours[..., 0] - now[0]
        apart = np.hypot(np.where(light > 0, light / 34, light / 24), np.hypot(colours[..., 1] - now[1], colours[..., 2] - now[2]) / 18)
        near = _nearness(one.box, width, height, rows, columns)
        alike = np.clip(1.6 - apart, 0, 1)
        weight = (near**4 * (alike + 0.02))[..., None]
        whole += weight
        field += weight * (its if old is None else _by(old, picture, one, its, rows, columns))
        share = np.maximum(share, (gaussian_filter(alike * np.clip(near * 3, 0, 1), max(width, height) / 500) * skin)[..., None])
    share = share[..., 0]
    result = picture.copy()
    put = rgb(colours - share[..., None] * field / np.maximum(whole, 1e-6))
    result[rows, columns] = np.where((share > 0)[..., None], put, picture[rows, columns])
    return result


def _by(old: np.ndarray, picture: np.ndarray, one: Shift, its: np.ndarray, rows: slice, columns: slice) -> np.ndarray:
    """A shadow does not move as far as the light beside it, and a red sleeve colours the wrist more than the fingers."""
    if one.tones is not None:
        return np.broadcast_to(its, (rows.stop - rows.start, columns.stop - columns.start, 3))
    high, wide = one.all_of_it.shape
    soft = max(_LEAST, _LOCAL * min((one.box[2] - one.box[0]) * old.shape[1], (one.box[3] - one.box[1]) * old.shape[0]))
    step = max(1, int(soft // 4))
    apart = np.clip(lab(picture[one.where][::step, ::step]) - lab(old[one.where][::step, ::step]) - its, -_ODD, _ODD)
    skin = one.all_of_it[::step, ::step].astype(np.float32)[..., None]
    around = (soft / step, soft / step, 0)
    near = gaussian_filter(apart * skin, around) / (gaussian_filter(skin, around) + 0.03)
    near = np.stack([np.asarray(Image.fromarray(near[..., colour]).resize((wide, high), Image.Resampling.BILINEAR)) for colour in range(3)], 2)
    field = np.broadcast_to(its, (rows.stop - rows.start, columns.stop - columns.start, 3)).astype(np.float32)
    field[one.where[0].start - rows.start : one.where[0].stop - rows.start, one.where[1].start - columns.start : one.where[1].stop - columns.start] += near
    return field


def _nearness(box: Box, width: int, height: int, rows: slice, columns: slice) -> np.ndarray:
    """1 in the middle of the place, less with the distance, 0 where nothing belongs to it any more."""
    left, top, right, bottom = box
    x = np.abs(np.arange(columns.start, columns.stop) / width - (left + right) / 2) / (right - left) * 2
    y = (np.arange(rows.start, rows.stop) / height - (top + bottom) / 2) / (bottom - top) * 2
    y = np.where(y > 0, y / 1.4, -y)
    return np.clip(1 - np.hypot(x[None], y[:, None]) / 1.9, 0, 1).astype(np.float32)


def left(old: np.ndarray, picture: np.ndarray, shift: Shift) -> np.ndarray:
    return _apart(lab(old[shift.where])[shift.skin], lab(picture[shift.where])[shift.skin], shift.tones)


def _apart(before: np.ndarray, after: np.ndarray, tones: np.ndarray | None) -> np.ndarray:
    """How far the middle of the skin moved. Where a face is half in light and half in shadow nothing lies in the middle, and it jumps from one to the other: there all of the skin counts."""
    if tones is not None:
        return np.array([_to_its_tones(own, new) for own, new in zip(tones, after.T)], np.float32)
    was, now = np.percentile(before, _MIDDLE, 0), np.percentile(after, _MIDDLE, 0)
    split = np.clip((max(one[4, 0] - one[2, 0] for one in (was, now)) - 7) / 3, 0, 1)
    return (1 - split) * (now - was)[3] + split * (now - was).mean(0)


def _least(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    by = after - before
    far = np.hypot(np.hypot(by[:, 0], by[:, 1]), by[:, 2])
    return np.median(by[far <= np.percentile(far, 25)], 0)


def _white(new: np.ndarray, one: Shift) -> np.ndarray:
    light, colour = one.pale
    lighter = np.clip((new[..., 0] - light) / (_CALM if one.tones is not None else _LEAST), 0, 1)
    return lighter * np.clip(2.5 - 2.5 * np.hypot(new[..., 1], new[..., 2]) / max(colour, 1e-6), 0, 1)


def _tones(skin: np.ndarray) -> np.ndarray | None:
    """Which steps of the three colours a drawn skin has, when it is a tone for the light and one for the shade with little between them. None for any other skin."""
    many = np.convolve(np.histogram(skin[:, 0], 100, (0, 100))[0], (1, 1, 1), "same")
    first = int(many.argmax())
    second = many.copy()
    second[max(0, first - 2) : first + 3] = 0
    if many[first] + second.max() < _FLAT * len(skin):
        return None
    return np.stack([maximum_filter1d(np.clip(_steps(one) / 0.03, 0, 1), 3) for one in skin.T])


def _to_its_tones(own: np.ndarray, new: np.ndarray) -> float:
    """A drawn hand that turned has more light and less shade in the same two tones. The shift is the smallest that lays the new ones on tones it had."""
    its, steps = _steps(new), np.arange(-40, 41)
    covered = [(own * np.roll(its, -step)).sum() - 0.015 * abs(step) for step in steps]
    return float(steps[int(np.argmax(covered))]) / 2


def _steps(colour: np.ndarray) -> np.ndarray:
    return gaussian_filter(np.histogram(colour, 560, (-140, 140))[0] / max(1, len(colour)), 1.0)


def _around(box: Box, width: int, height: int) -> tuple[slice, slice]:
    """The place with what belongs to it: ears and neck, or the arm."""
    left, top, right, bottom = box
    across, down = (right - left) * 0.5, bottom - top
    return (slice(max(0, int((top - down * 0.4) * height)), min(height, round((bottom + down * 0.8) * height))), slice(max(0, int((left - across) * width)), min(width, round((right + across) * width))))


def _inside(box: Box, width: int, height: int, rows: slice, columns: slice, wide: float = 0.6) -> np.ndarray:
    left, top, right, bottom = box
    x = (np.arange(columns.start, columns.stop) / width - (left + right) / 2) / (right - left) * 2
    y = (np.arange(rows.start, rows.stop) / height - (top + bottom) / 2) / (bottom - top) * 2
    return x[None] ** 2 + y[:, None] ** 2 < wide


def _tone(before: np.ndarray, inside: np.ndarray, part: str, known: list[np.ndarray]) -> np.ndarray | None:
    here = before[inside]
    if not len(here):
        return None
    if part != "face":
        colour = here[:, 1:]
        if known:
            skin = np.any([np.hypot(*(colour - face[1:]).T) < 14 for face in known], 0)
        else:
            skin = (colour[:, 0] > 2) & (np.hypot(*colour.T) > 7) & (np.abs(np.degrees(np.arctan2(colour[:, 1], colour[:, 0])) - 48) < 34)
        here = here[skin] if skin.mean() > 0.25 else here[:0]
        if not len(here):
            return None
    tone = np.median(here, 0)
    close = np.abs(here - tone).max(1) < 20
    return np.median(here[close], 0) if close.any() else tone


def _near(colours: np.ndarray, tone: np.ndarray, light: float, colour: float) -> np.ndarray:
    return (np.abs(colours[..., 0] - tone[0]) < light) & (np.hypot(colours[..., 1] - tone[1], colours[..., 2] - tone[2]) < colour)


def lab(colours: np.ndarray) -> np.ndarray:
    linear = np.where(colours > 0.04045, ((np.maximum(colours, 0) + 0.055) / 1.055) ** 2.4, colours / 12.92)
    x = linear @ _FROM_LINEAR.T
    f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1).astype(np.float32)


def rgb(colours: np.ndarray) -> np.ndarray:
    y = (colours[..., 0] + 16) / 116
    f = np.stack([y + colours[..., 1] / 500, y, y - colours[..., 2] / 200], -1)
    linear = np.clip(np.where(f > 0.2069, f**3, (f - 16 / 116) / 7.787) @ _TO_LINEAR.T, 0, 1)
    return np.where(linear > 0.0031308, 1.055 * linear ** (1 / 2.4) - 0.055, 12.92 * linear).astype(np.float32)
