"""Skin that a model gave another shade on the way gets its own back: measured on both pictures, moved through a soft mask."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import binary_opening, distance_transform_edt, gaussian_filter, maximum_filter1d

from .moved import Box

_EDGE = 12
_ENOUGH = 40
_CALM = 0.5
_ROUNDS = 3
_CHANCE = 3
_KEPT = 1 / 3
_STAYED = 0.99
_MOST_OF_IT = 0.6
_PALE = 0.4
_STEEP = 15
_LEAST = 6.0
_NEARLY = 3
_NEW = 12.0
_SAME = (25, 14, 14)
_CLOSE = (5, 3, 4)
_FLAT = 0.68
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
    tilt: np.ndarray
    """How much more its two colours moved with each step of lightness. A bright coat throws its colour into the shade first."""
    seen: int
    where: tuple[slice, slice]
    skin: np.ndarray
    tones: np.ndarray | None
    light: tuple[float, float]
    """How dark its shade and how light its lit side are in the new picture."""
    pale: float
    """The least colour it has there. What is lighter than its lit side, has less colour and was not there before is no skin: teeth, the white of an eye."""
    kept: float
    """Which share of it has the very pixels it had."""


@dataclass(frozen=True)
class Skin:
    picture: np.ndarray
    moved: tuple[Shift, ...]


def skin_back(old: np.ndarray, new: np.ndarray, places: Iterable[tuple[str, Box]], most: float = 16.0, beside: bool = False) -> Skin:
    """Both are red, green and blue from 0 to 1 and of one size. `places` are the faces and hands of the old picture, as
    shares of it. Only what differs between the two is touched. A shift larger than `most` was asked for and stays.
    `beside` says that something was asked for on the skin, a blush or mud: then the skin that moved least tells what the model did by itself.
    One shift for a whole face or hand: a model moves its skin evenly, and what differs from cheek to chin is a new expression."""
    height, width = old.shape[:2]
    changed = (np.abs(new - old) > _CALM / 255).any(2)
    moved: list[Shift] = []
    known: list[np.ndarray] = []
    places = sorted(places, key=lambda one: one[0] != "face")
    for part, box in places:
        rows, columns = _around(box, width, height)
        its = changed[rows, columns]
        before, after = lab(old[rows, columns]), lab(new[rows, columns])
        inside = _inside(box, width, height, rows, columns)
        tone = _tone(before, inside, part, known)
        if part == "face" and tone is not None:
            known.append(tone)
        if tone is None or its.sum() < _ENOUGH:
            continue
        like = _near(before, tone, 34, 14)
        own = inside & like
        kept = 1 - its[own].mean() if own.any() else 0
        all_of_it = its & like & _near(after, tone, 42, 28)
        if kept > _KEPT:
            all_of_it &= (after[..., 0] < tone[0]) | (np.hypot(after[..., 1], after[..., 2]) > _PALE * np.hypot(*tone[1:]))
        skin = all_of_it & inside
        if skin.sum() < max(_ENOUGH, 0.01 * inside.sum()):
            skin = all_of_it & _neck(box, width, height, rows, columns) if part == "face" else all_of_it
            for _, other in places:
                skin &= other == box or ~_inside(other, width, height, rows, columns, 2)
        if skin.sum() < max(_ENOUGH, 0.004 * its.size):
            continue
        tones = _tones(before[own])
        by = _least(before[skin], after[skin]) if beside else _apart(before[skin], after[skin], tones)
        same = skin & (np.abs(after - before - by) < (_CLOSE if beside else _SAME)).all(2)
        if beside or same.sum() > skin.sum() / 2:
            closer = _apart(before[same], after[same], tones)
            if np.abs(closer - by).max() < _NEARLY:
                skin, by = same, closer
        its_new = before[skin] + by
        shade, lit = np.percentile(its_new[:, 0], (10, 90)).tolist()
        pale = float(np.percentile(np.hypot(its_new[:, 1], its_new[:, 2]), 10))
        tilt = _tilt(before[skin], after[skin], tones)
        moved.append(Shift(part, box, np.median(before[skin], 0), by, tilt, int(skin.sum()), (rows, columns), skin, tones, (shade, lit), pale, kept))
    moving = [one for one in moved if one.by.any() and abs(one.by[0]) <= most and np.hypot(*one.by[1:]) <= 1.5 * most and not _wanted(one, beside)]
    if not moving:
        return Skin(new, tuple(moved))
    area = tuple(slice(min(one.where[side].start for one in moving), max(one.where[side].stop for one in moving)) for side in (0, 1))
    untouched = _untouched(changed)[area]
    was, now = lab(old[area]), lab(new[area])
    nears = [_nearness(one.box, width, height, *area) for one in moving]
    skins = [_begins(untouched, was, one, width) * _follows(was, now, one, width, height, area) * (1 - _white(was, now, one, _mouth(one, height, area[0]))) for one in moving]
    stayed = [_stayed(was, now, one, near) for one, near in zip(moving, nears)]
    picture, still = new, [(one.by, one.tilt) for one in moving]
    for _ in range(_ROUNDS):
        picture = _shifted(picture, area, skins, stayed, moving, still)
        still = [left(old, picture, one) for one in moving]
    return Skin(picture, tuple(moved))


def _wanted(one: Shift, beside: bool) -> bool:
    """Where a good part of a face stayed as it was, a darker piece lies under the brim of a new hat or behind new glasses, and a red one is the blush that was asked for."""
    return one.kept > _KEPT and (beside or one.by[0] < 0)


def _begins(untouched: np.ndarray, was: np.ndarray, one: Shift, width: int) -> np.ndarray:
    """0 on what was left as it was, 1 a little beside it. Below a face that stayed, the neck changes little by little, and so must the shift."""
    wide = (one.box[2] - one.box[0]) * width
    begins = np.clip(distance_transform_edt(~untouched) / min(_EDGE, max(1, wide / 20)), 0, 1)
    if one.kept <= _STAYED:
        return begins
    return np.minimum(begins, np.clip(distance_transform_edt(~(untouched & _near(was, one.was, 34, 14))) / (wide / 3), 0, 1))


def _untouched(changed: np.ndarray) -> np.ndarray:
    """What was left as it was, without the single pixels of a new face that hit their old number by chance."""
    wide = 2 * _CHANCE
    return binary_opening(np.pad(~changed, wide, mode="edge"), iterations=_CHANCE)[wide:-wide, wide:-wide]


def _follows(old: np.ndarray, new: np.ndarray, one: Shift, width: int, height: int, area: tuple[slice, slice]) -> np.ndarray:
    """0 where a model that moved the skin left something nearly as it was: the wall behind a face or a scarf below it may have the colour of skin."""
    by, little = new - old, np.linalg.norm(one.by) / 4
    calm = binary_opening(gaussian_filter(np.linalg.norm(by, axis=2), _CHANCE) < little, iterations=2 * _CHANCE)
    if one.kept > _STAYED:
        return np.maximum(_within(_nearness(one.box, width, height, *area)), np.clip(distance_transform_edt(~calm) / _EDGE, 0, 1))
    wide = (one.box[2] - one.box[0]) * width
    thick = min(2 * _CHANCE, max(1, round(wide / 40)))
    within = np.clip((0.75 - _out(one.box, width, height, *area)) / 0.2, 0, 1)
    without_grain = np.linalg.norm(gaussian_filter(by, (max(1, thick / 2), max(1, thick / 2), 0)), axis=2)
    calm |= binary_opening((without_grain < little) & (within < 0.5), iterations=thick)
    return np.maximum(within, np.clip(distance_transform_edt(~calm) / min(_EDGE, max(1, wide / 20)), 0, 1))


def _shifted(picture: np.ndarray, area: tuple[slice, slice], skins: list[np.ndarray], stayed: list[np.ndarray], moving: list[Shift], by: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """All places at once: where a hand touches a face, each pixel takes from both as much as it is near to them. Lit skin moves as a whole, a shadow less, as it does when a model lightens a face, and black stays black."""
    height, width = picture.shape[:2]
    rows, columns = area
    colours = lab(picture[area])
    whole, field, share = (np.zeros((*colours.shape[:2], wide), np.float32) for wide in (1, 3, 1))
    for one, (its, tilt), skin, old_skin in zip(moving, by, skins, stayed):
        now = one.was + its
        near = _nearness(one.box, width, height, rows, columns)
        alike = np.maximum(_alike(colours, now, one.light, _within(near)), old_skin)
        weight = (near**4 * (alike + 0.02))[..., None]
        whole += weight
        by_light = np.clip(colours[..., :1], *one.light) - now[0]
        field += weight * (its + by_light * (0, *tilt)) * (1 if one.tones is not None else _measure(colours, one.was, now))
        share = np.maximum(share, (gaussian_filter(alike * np.clip(near * 3, 0, 1), max(width, height) / 500) * skin)[..., None])
    share = share[..., 0]
    result = picture.copy()
    put = rgb(colours - share[..., None] * field / np.maximum(whole, 1e-6))
    result[rows, columns] = np.where((share > 0)[..., None], put, picture[rows, columns])
    return result


def _alike(colours: np.ndarray, tone: np.ndarray, ends: tuple[float, float], within: np.ndarray) -> np.ndarray:
    light = colours[..., 0] - tone[0]
    shade, lit = (1.5 * abs(end - tone[0]) * within for end in ends)
    apart = np.hypot(np.where(light > 0, light / np.maximum(min(34, 14 + 0.6 * tone[0]), lit), light / np.maximum(24, shade)), np.hypot(colours[..., 1] - tone[1], colours[..., 2] - tone[2]) / 18)
    return np.clip((1.6 - apart) / (1 - 0.4 * within), 0, 1)


def _stayed(old: np.ndarray, new: np.ndarray, one: Shift, near: np.ndarray) -> np.ndarray:
    """1 where skin is still skin though a bright coat throws its colour on it: without its share of the shift the glow would get an edge."""
    far = np.abs(new - old - one.by)
    same = np.clip((22 - far[..., 0]) / 8, 0, 1) * np.clip((42 - np.hypot(far[..., 1], far[..., 2])) / 14, 0, 1)
    return same * _alike(old, one.was, tuple(end - one.by[0] for end in one.light), _within(near))


def _measure(colours: np.ndarray, was: np.ndarray, now: np.ndarray) -> np.ndarray:
    """How much of the shift each spot takes, for lightness and for the two colours. Where colour goes away a pale spot gives less, or it would turn grey and then green. Where colour comes back a freckle that kept its own gets less, or it would glow."""
    lightness = np.clip(colours[..., 0] / max(now[0], 1), 0, 1)
    its, middle, its_own = np.hypot(colours[..., 1], colours[..., 2]), np.hypot(*now[1:]), np.hypot(*was[1:])
    if middle > its_own:
        colour = np.clip(its / middle, 0, 1)
    else:
        back = was[1:] - now[1:]
        far = max(np.hypot(*back), 1e-6)
        room = far + max(far, its_own / 2)
        colour = lightness * np.clip(1 - (colours[..., 1:] - now[1:]) @ back / far / room, 0, 1)
    return np.stack([lightness, colour, colour], -1)


def _nearness(box: Box, width: int, height: int, rows: slice, columns: slice) -> np.ndarray:
    """1 in the middle of the place, less with the distance, 0 where nothing belongs to it any more."""
    left, top, right, bottom = box
    x = np.abs(np.arange(columns.start, columns.stop) / width - (left + right) / 2) / (right - left) * 2
    y = (np.arange(rows.start, rows.stop) / height - (top + bottom) / 2) / (bottom - top) * 2
    y = np.where(y > 0, y / 1.4, -y)
    return np.clip(1 - np.hypot(x[None], y[:, None]) / 1.9, 0, 1).astype(np.float32)


def left(old: np.ndarray, picture: np.ndarray, shift: Shift) -> tuple[np.ndarray, np.ndarray]:
    before, after = lab(old[shift.where])[shift.skin], lab(picture[shift.where])[shift.skin]
    rest, most = _apart(before, after, shift.tones), np.inf if shift.tones is None else np.abs(shift.by)
    return np.clip(rest, -most, most), _tilt(before, after, shift.tones)


def _apart(before: np.ndarray, after: np.ndarray, tones: np.ndarray | None) -> np.ndarray:
    """How far the middle of the skin moved. Where a face is half in light and half in shadow nothing lies in the middle, and it jumps from one to the other: there all of the skin counts."""
    if tones is not None:
        return np.array([_to_its_tones(own, new) for own, new in zip(tones, after.T)], np.float32)
    was, now = np.percentile(before, _MIDDLE, 0), np.percentile(after, _MIDDLE, 0)
    split = np.clip((max(one[4, 0] - one[2, 0] for one in (was, now)) - 7) / 3, 0, 1)
    lightness = (1 - split) * (now - was)[3] + split * (now - was).mean(0)
    if not _in_place(before, after):
        return lightness
    level = _tilt(before, after, None) * (after[:, :1] - np.median(before[:, 0]) - lightness[0])
    return np.array([lightness[0], *(_agreed(one) for one in ((after - before)[:, 1:] - level).T)], np.float32)


def _tilt(before: np.ndarray, after: np.ndarray, tones: np.ndarray | None) -> np.ndarray:
    if tones is not None or not _in_place(before, after):
        return np.zeros(2, np.float32)
    lit = after[:, 0] > np.median(after[:, 0])
    if min(lit.sum(), (~lit).sum()) < 3 * _ENOUGH:
        return np.zeros(2, np.float32)
    high, low = (np.array([np.median(after[side, 0]), *(_agreed(one) for one in (after - before)[side, 1:].T)]) for side in (lit, ~lit))
    return ((high - low)[1:] / max(_STEEP, high[0] - low[0])).astype(np.float32)


def _in_place(before: np.ndarray, after: np.ndarray) -> bool:
    """Whether light and shade still lie where they lay. When a hand turned, a spot tells nothing about itself."""
    one, other = before[:, 0] - before[:, 0].mean(), after[:, 0] - after[:, 0].mean()
    return float(one @ other) > 0.5 * float(np.sqrt((one @ one) * (other @ other)))


def _agreed(by: np.ndarray) -> float:
    """What most of the skin moved by, without the cheeks that were given a blush."""
    by = np.sort(by)
    many = int(_MOST_OF_IT * (len(by) - 1))
    first = int(np.argmin(by[many:] - by[: len(by) - many]))
    return float(np.median(by[first : first + many + 1]))


def _least(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    by = after - before
    far = np.hypot(np.hypot(by[:, 0], by[:, 1]), by[:, 2])
    return np.median(by[far <= np.percentile(far, 25)], 0)


def _white(old: np.ndarray, new: np.ndarray, one: Shift, mouth: np.ndarray) -> np.ndarray:
    """1 on teeth. A bright spot of light on a brow or cheek is as pale as they are, but it lay on skin that was bright before."""
    lighter = np.clip((new[..., 0] - one.light[1]) / (_CALM if one.tones is not None else _LEAST), 0, 1)
    white = lighter * np.clip(2.5 - 2.5 * np.hypot(new[..., 1], new[..., 2]) / max(one.pale, 1e-6), 0, 1)
    if one.tones is not None:
        return white
    far = new - old - one.by
    far = np.hypot(np.maximum(far[..., 0], 0), 1.5 * np.minimum(far[..., 1], 0)) / _NEW - 1
    return gaussian_filter(white * np.clip(far - 1 + mouth, 0, 1), 1)


def _mouth(one: Shift, height: int, rows: slice) -> np.ndarray:
    """1 in the lower part of a face, where teeth are looked for first."""
    down = (np.arange(rows.start, rows.stop) / height - one.box[1]) / (one.box[3] - one.box[1])
    return (one.part == "face") * np.clip((down - 0.5) / 0.16, 0, 1)[:, None]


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


def _within(near: np.ndarray) -> np.ndarray:
    """1 on the face or hand itself, 0 on what lies around it."""
    return np.clip((near - 0.35) / 0.12, 0, 1)


def _inside(box: Box, width: int, height: int, rows: slice, columns: slice, wide: float = 0.6) -> np.ndarray:
    return _out(box, width, height, rows, columns) < wide


def _out(box: Box, width: int, height: int, rows: slice, columns: slice) -> np.ndarray:
    """0 in the middle of the place, 1 on the round that touches its four sides."""
    left, top, right, bottom = box
    x = (np.arange(columns.start, columns.stop) / width - (left + right) / 2) / (right - left) * 2
    y = (np.arange(rows.start, rows.stop) / height - (top + bottom) / 2) / (bottom - top) * 2
    return x[None] ** 2 + y[:, None] ** 2


def _neck(box: Box, width: int, height: int, rows: slice, columns: slice) -> np.ndarray:
    left, _, right, bottom = box
    x, y = np.arange(columns.start, columns.stop) / width, np.arange(rows.start, rows.stop) / height
    return (left < x[None]) & (x[None] < right) & (y[:, None] > bottom)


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
        lit = here[here[:, 0] > min((face[0] for face in known), default=0) - 20]
        here = lit if len(lit) > len(here) / 4 else here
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
