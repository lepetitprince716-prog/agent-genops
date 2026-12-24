"""Which part of a finished picture goes out, and where its words stand then."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from PIL import Image

Box = tuple[float, float, float, float]
LOSES = 0.7
"""Where words have to be set anew, the frame may go so far that only this much is left of it."""
WIDER = 1.12
"""A poster on paper of its own gets more of it before its words are set anew."""
CORNERED = 1.02
"""The same where it lies above and to the left of the picture. More would push the words away from its edge."""
WIDER_ROUND = 1.7
"""The same where the paper lies all around the picture."""
STRIP = 0.36
"""Where such paper stands beside a tall picture on a sheet that stands as well, it takes this much of the width."""
BESIDE = 0.62
"""Where the words get coloured paper of their own, the picture takes this much of the sheet."""
LYING = 1.2
"""From this shape on that paper lies beside the picture, below it on all others."""
STAYS = 0.93
"""Words may keep their places when the frame around them still holds this much of what the picture is about."""


@dataclass(frozen=True)
class Layout:
    """`picture` is where the whole picture without words lies and `frame` is what goes out, both as left, top, right, bottom in units of the composition.

    `room` is how far the person may move the frame, as shares of its own sides, and `at` where between both ends it lies.
    """

    picture: Box
    frame: Box
    composition: Mapping[str, Any] | None = None
    paper: str = ""
    seen: Box | None = None
    """How much of the picture is seen, when paper follows before its own edge."""
    at: tuple[float, float] = (0.5, 0.5)
    room: tuple[float, float] = (0, 0)
    set_anew: bool = False

    @property
    def size(self) -> tuple[float, float]:
        return self.frame[2] - self.frame[0], self.frame[3] - self.frame[1]

    def left(self) -> float:
        """How much of the picture can still be seen."""
        seen = self.seen or self.picture
        across, down = (max(0, min(seen[side + 2], self.frame[side + 2]) - max(seen[side], self.frame[side])) / (self.picture[side + 2] - self.picture[side]) for side in (0, 1))
        return across * down

    def share(self) -> float:
        """How much of the picture's width one frame is wide."""
        return self.size[0] / (self.picture[2] - self.picture[0])


def whole(width: int, height: int, composition: Mapping[str, Any] | None = None) -> Layout:
    tall = 1000 * height / width
    if composition is None:
        return Layout((0, 0, 1000, tall), (0, 0, 1000, tall))
    left, top = composition["at"]
    return Layout((left, top, left + 1000, top + tall), (0, 0, *composition["canvas"]), composition, composition["paper"])


def cut(
    layout: Layout, aspect: float, weight: np.ndarray, *, ink: Sequence[Box] = (), at: tuple[float, float] | None = None,
    set_anew: Callable[[Mapping[Box, float], Mapping[Box, float]], tuple[Box, Mapping[str, Any]] | None] = lambda windows, papered: None, spare_paper: str = "#ffffff", printed: Box = (0, 0, 1, 1),
) -> Layout:
    """The frame of this shape. Words are never cut: they stay inside, or get more paper, or are set again by `set_anew(windows, papered)`, which says which of them it took. `papered` are parts that leave room for paper below or beside them, the whole picture first. For each of them it is told how much it loses of what the picture is about.

    `printed` is the part inside the bare edge of a print. Nobody wants that edge on two sides only, so a cut that takes it off somewhere takes it off everywhere.
    The windows and `printed` are shares of the picture. `weight` is a grid over the picture that says what it is about. `at` is where the person put the frame, from 0 to 1 along both sides.
    """
    left, top, right, bottom = layout.frame
    picture_w, picture_h = layout.picture[2] - layout.picture[0], layout.picture[3] - layout.picture[1]
    inside = tuple(layout.picture[side % 2] + share * (picture_w, picture_h)[side % 2] for side, share in enumerate(printed))
    if not layout.paper and _spoils_the_edge(layout.frame, inside, aspect):
        left, top, right, bottom = inside
    else:
        # What stays of the edge stays even.
        at = at or ((0.5, 0.5) if inside != layout.picture else None)
        inside = layout.picture
    wide, high = right - left, bottom - top
    w = min(wide, high * aspect)
    h = w / aspect
    if layout.composition is None:
        return _resting(layout, _placed(layout, w, h, weight, (left, right - w), (top, bottom - h), at), (left, right - w), (top, bottom - h))
    air = 0.04 * min(w, h)
    inner = [f(side) for f, side in zip((min, min, max, max), zip(*ink))] if ink else [wide / 2, high / 2] * 2
    inner = max(inner[0] - air, left), max(inner[1] - air, top), min(inner[2] + air, right), min(inner[3] + air, bottom)
    along, down = (inner[2] - w, inner[0]), (inner[3] - h, inner[1])
    # A picture that hangs inside its paper is never cut. There the paper gives way.
    hangs = bool(layout.paper) and all(far > 1 for far in (layout.picture[0] - left, layout.picture[1] - top, right - layout.picture[2], bottom - layout.picture[3]))
    if not hangs and along[0] <= along[1] + 1e-6 and down[0] <= down[1] + 1e-6:
        room_x, room_y = (max(along[0], left), min(along[1], right - w)), (max(down[0], top), min(down[1], bottom - h))
        frame, freely = _placed(layout, w, h, weight, room_x, room_y, at), _placed(layout, w, h, weight, (left, right - w), (top, bottom - h), None)
        if _caught(layout, frame, weight) >= STAYS * _caught(layout, freely, weight):
            return _resting(layout, frame, room_x, room_y)
    full_w = max(wide, high * aspect)
    full_h = full_w / aspect
    bleeds_sideways = layout.picture[0] <= left + 1 and layout.picture[2] >= right - 1
    if layout.paper and full_w * full_h <= (WIDER_ROUND if hangs else CORNERED if in_the_corner(layout.composition) else WIDER) * wide * high and not (bleeds_sideways and full_w > wide * 1.04):
        return replace(layout, frame=_with_more_paper(layout, full_w, full_h))
    part_w = min(inside[2] - inside[0], (inside[3] - inside[1]) * aspect)
    bare = Layout(layout.picture, layout.picture)
    room_x, room_y = (inside[0], inside[2] - part_w), (inside[1], inside[3] - part_w / aspect)
    part = _placed(bare, part_w, part_w / aspect, weight, room_x, room_y, at)
    in_shares = lambda box: tuple((side - layout.picture[n % 2]) / (picture_w, picture_h)[n % 2] for n, side in enumerate(box))
    parts = {in_shares(box): (box, lost) for box, lost in ({part: 0.0} if at else _others(bare, part, weight, room_x, room_y)).items()}
    windows = {window: lost for window, (_, lost) in parts.items()}
    w, h = inside[2] - inside[0], inside[3] - inside[1]
    w, h = (w, min(h, w / (aspect * BESIDE))) if aspect > LYING else (min(w, h * aspect / BESIDE), h)
    smaller = _placed(bare, w, h, weight, (inside[0], inside[2] - w), (inside[1], inside[3] - h), None)
    papered = {in_shares(inside): 0.0, in_shares(smaller): _lost(bare, smaller, inside, weight)}
    if _has_a_strip(layout) and aspect <= LYING:
        w = min(inside[2] - inside[0], (inside[3] - inside[1]) * aspect * (1 - STRIP))
        narrow = _placed(bare, w, inside[3] - inside[1], weight, (inside[0], inside[2] - w), (inside[1], inside[1]), None)
        if (lost := _lost(bare, narrow, inside, weight)) <= 1 - LOSES:
            papered[in_shares(narrow)] = lost
    if found := set_anew(windows, papered):
        window, composition = found
        full_wide = 1000 / (window[2] - window[0])
        full_high = full_wide * picture_h / picture_w
        x, y = composition["at"][0] - full_wide * window[0], composition["at"][1] - full_high * window[1]
        rests = _resting(bare, parts[window][0], room_x, room_y) if window in parts else bare
        picture, seen = (x, y, x + full_wide, y + full_high), (*composition["at"], composition["at"][0] + 1000, composition["at"][1] + composition["tall"])
        return Layout(picture, (0, 0, *composition["canvas"]), composition, composition["paper"], seen, rests.at, rests.room, set_anew=True)
    paper = layout.paper or spare_paper
    return replace(layout, paper=paper, frame=_with_more_paper(replace(layout, paper=paper), full_w, full_h))


def _others(layout: Layout, frame: Box, weight: np.ndarray, room_x: tuple[float, float], room_y: tuple[float, float]) -> dict[Box, float]:
    """This frame, and some further along where the words may have a calmer place, each with the share it loses of what the picture is about."""
    wide, high = frame[2] - frame[0], frame[3] - frame[1]
    most = _caught(layout, frame, weight)
    lost = {(float(x), float(y), float(x) + wide, float(y) + high): 0.0 for x, y in zip(np.linspace(*room_x, 25), np.linspace(*room_y, 25))}
    lost = {box: max(0.0, 1 - _caught(layout, box, weight) / most) for box in lost}
    apart = lambda one, other: abs(one[0] - other[0]) + abs(one[1] - other[1])
    found = {frame: 0.0}
    for bearable in (1 - STAYS, 1 - LOSES):
        good = [box for box, share in lost.items() if share <= bearable]
        for box in (good[0], good[-1]) if good else ():
            if all(apart(box, other) > 0.05 * (wide + high) for other in found):
                found[box] = lost[box]
    return found


def _spoils_the_edge(frame: Box, inside: Box, aspect: float) -> bool:
    wide, high = frame[2] - frame[0], frame[3] - frame[1]
    w = min(wide, high * aspect)
    lost = (wide - w) / 2, (high - w / aspect) / 2
    return any(lost[side] > 0.35 * min(inside[side] - frame[side], frame[side + 2] - inside[side + 2]) for side in (0, 1)) and inside != frame


def _resting(layout: Layout, frame: Box, room_x: tuple[float, float], room_y: tuple[float, float]) -> Layout:
    sides = [(frame[side], *room, frame[side + 2] - frame[side]) for side, room in ((0, room_x), (1, room_y))]
    at = tuple(float((now - low) / (high - low)) if high - low > 1 else 0.5 for now, low, high, _ in sides)
    return replace(layout, frame=frame, at=at, room=tuple(float((high - low) / long) if high - low > 1 else 0 for _, low, high, long in sides))


def _lost(layout: Layout, part: Box, whole: Box, weight: np.ndarray) -> float:
    return max(0.0, 1 - _caught(layout, part, weight) / max(_caught(layout, whole, weight), 1e-6))


def with_faces(weight: np.ndarray, faces: Sequence[Box]) -> np.ndarray:
    """The same grid with the heads in it, which count more than all the rest: a cut that loses one is no cut. `faces` are in shares of the picture."""
    rows, columns = weight.shape
    heads = np.zeros_like(weight)
    largest = max((right - left for left, _, right, _ in faces), default=0)
    for left, top, right, bottom in faces:
        wide, high = right - left, bottom - top
        x, y = ((np.arange(count) + 0.5) / count for count in (columns, rows))
        head = ((y > top - 0.6 * high) & (y < bottom + 0.15 * high))[:, None] * ((x > left - 0.2 * wide) & (x < right + 0.2 * wide))
        # Of two that cannot both stay, the one further up is the person and the other the dog.
        heads += head * min(1, 2 * wide / largest) * (1.4 - (top + bottom) / 2) / max(head.sum(), 1)
    return weight + heads * 2 * weight.sum() / heads.sum() if heads.any() else weight


def _caught(layout: Layout, frame: Box, weight: np.ndarray) -> float:
    rows, columns = weight.shape
    left, top, right, bottom = layout.picture
    x0, x1 = (min(max((side - left) / (right - left), 0), 1) * columns for side in (frame[0], frame[2]))
    y0, y1 = (min(max((side - top) / (bottom - top), 0), 1) * rows for side in (frame[1], frame[3]))
    across = np.clip(np.minimum(np.arange(columns) + 1, x1) - np.maximum(np.arange(columns), x0), 0, 1)
    down = np.clip(np.minimum(np.arange(rows) + 1, y1) - np.maximum(np.arange(rows), y0), 0, 1)
    return float(down @ weight @ across / weight.sum())


def in_the_corner(composition: Mapping[str, Any]) -> bool:
    """The picture runs out to the lower right of its paper, with words above it and to its left."""
    (left, top), (wide, high) = composition["at"], composition["canvas"]
    return bool(composition["paper"]) and left > 1 and top > 1 and left + 1000 >= wide - 1 and top + composition["tall"] >= high - 1


def _has_a_strip(layout: Layout) -> bool:
    """The paper stands on one side of the picture over its full height."""
    (left, top, right, bottom), (x, y, end, foot) = layout.frame, layout.picture
    return bool(layout.paper) and y <= top + 1 and foot >= bottom - 1 and (x > left + 1) != (end < right - 1)


def _with_more_paper(layout: Layout, wide: float, high: float) -> Box:
    left, top, right, bottom = layout.frame
    if _has_a_strip(layout):
        # The picture keeps its corner and the small text its foot. The paper grows above them and on the side of the strip.
        return (right - wide if layout.picture[0] > left + 1 else left), bottom - high, (right if layout.picture[0] > left + 1 else left + wide), bottom
    x = (left + right - wide) / 2
    # A picture that hangs from the upper edge keeps hanging there.
    y = top if layout.composition["paper"] and layout.picture[1] <= top + 1 else (top + bottom - high) / 2
    return x, y, x + wide, y + high


def _placed(layout: Layout, w: float, h: float, weight: np.ndarray, room_x: tuple[float, float], room_y: tuple[float, float], at: tuple[float, float] | None) -> Box:
    if at:
        x, y = (low + (high - low) * min(max(share, 0), 1) for (low, high), share in zip((room_x, room_y), at))
        return x, y, x + w, y + h
    rows, columns = weight.shape
    left, top, right, bottom = layout.picture
    # Faces are in the upper part of a figure.
    upper = weight * np.linspace(1.15, 0.85, rows)[:, None]

    def best(low: float, high: float, long: float, sums: np.ndarray, begin: float, end: float) -> float:
        if high - low < 1e-6:
            return low
        total = np.concatenate([[0], np.cumsum(sums)])
        places = np.linspace(low, high, 41)
        cells = np.arange(len(total))
        inside = [np.interp((np.array([p, p + long]) - begin) / (end - begin) * len(sums), cells, total) for p in places]
        caught = np.array([b - a for a, b in inside]) / max(total[-1], 1e-6)
        middle = np.sum(sums * (np.arange(len(sums)) + 0.5)) / max(total[-1], 1e-6) / len(sums) * (end - begin) + begin
        away = np.abs(places + long / 2 - middle) / (end - begin)
        off = np.abs(places - (low + high) / 2) / (end - begin)
        return float(places[np.argmax(caught - 0.35 * away - 0.3 * off)])

    x = best(*room_x, w, upper.sum(axis=0), left, right)
    y = best(*room_y, h, upper.sum(axis=1), top, bottom)
    return x, y, x + w, y + h


def ground(picture: np.ndarray, layout: Layout, size: tuple[int, int] | None = None, bleed: float = 0) -> tuple[np.ndarray, float, int]:
    """The picture and its paper without any words, pixels for one unit, and the pixels of bleed on each side.

    Without `size` the picture keeps its own pixels, untouched. `bleed` is in units and comes from the picture where it has more, else from a mirror of its edge.
    """
    height, width = picture.shape[:2]
    scale = size[0] / layout.size[0] if size else width / (layout.picture[2] - layout.picture[0])
    out_w, out_h = size or (max(1, round(layout.size[0] * scale)), max(1, round(layout.size[1] * scale)))
    edge = int(np.ceil(bleed * scale))
    x, y = ((layout.picture[side] - layout.frame[side]) * scale for side in (0, 1))
    pic_w, pic_h = ((layout.picture[side + 2] - layout.picture[side]) * scale for side in (0, 1))
    if not size:
        x, y, pic_w, pic_h = round(x), round(y), width, height
    room = 0 if layout.paper else edge
    left, top = max(-room, round(x)), max(-room, round(y))
    right, bottom = min(out_w + room, round(x + pic_w)), min(out_h + room, round(y + pic_h))
    if layout.seen and layout.paper:
        left, top, right, bottom = (f(side, round((edge_ - layout.frame[n % 2]) * scale)) for n, (f, side, edge_) in enumerate(zip((max, max, min, min), (left, top, right, bottom), layout.seen)))
    source = (left - x) * width / pic_w, (top - y) * height / pic_h, (right - x) * width / pic_w, (bottom - y) * height / pic_h
    seen = _read(picture, source, (right - left, bottom - top)) if right > left and bottom > top else np.empty((0, 0, picture.shape[2]), np.uint8)
    if layout.paper:
        sheet = np.empty((out_h, out_w, picture.shape[2]), np.uint8)
        sheet[:] = [*(int(layout.paper[at:at + 2], 16) for at in (1, 3, 5)), 255][: picture.shape[2]]
        if seen.size:
            sheet[top:bottom, left:right] = seen
        seen, left, top, right, bottom = sheet, 0, 0, out_w, out_h
    gaps = ((top + edge, out_h + edge - bottom), (left + edge, out_w + edge - right), (0, 0))
    return (np.pad(seen, gaps, mode="symmetric") if any(map(sum, gaps)) else seen), scale, edge


def _read(picture: np.ndarray, box: Box, size: tuple[int, int]) -> np.ndarray:
    height, width = picture.shape[:2]
    left, top, right, bottom = max(box[0], 0), max(box[1], 0), min(box[2], width), min(box[3], height)
    if max(abs(right - left - size[0]), abs(bottom - top - size[1]), abs(left - round(left)), abs(top - round(top))) < 1e-3:
        return picture[round(top):round(top) + size[1], round(left):round(left) + size[0]].copy()
    return np.array(Image.fromarray(picture).resize(size, Image.Resampling.LANCZOS, box=(left, top, right, bottom)))
