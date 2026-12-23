"""Which part of a finished picture goes out, and where its words stand then."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from PIL import Image

Box = tuple[float, float, float, float]
WIDER = 1.5
"""A poster on paper of its own gets more of it before its words are set anew."""
STAYS = 0.8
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
    at: tuple[float, float] = (0.5, 0.5)
    room: tuple[float, float] = (0, 0)
    set_anew: bool = False

    @property
    def size(self) -> tuple[float, float]:
        return self.frame[2] - self.frame[0], self.frame[3] - self.frame[1]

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
    set_anew: Callable[[Box], Mapping[str, Any] | None] = lambda window: None, spare_paper: str = "#ffffff",
) -> Layout:
    """The frame of this shape. Words are never cut: they stay inside, or get more paper, or are set again by `set_anew(window of the picture in shares)`.

    `weight` is a grid over the picture that says what it is about. `at` is where the person put the frame, from 0 to 1 along both sides.
    """
    left, top, right, bottom = layout.frame
    wide, high = right - left, bottom - top
    w = min(wide, high * aspect)
    h = w / aspect
    if layout.composition is None:
        return _resting(layout, _placed(layout, w, h, weight, (left, right - w), (top, bottom - h), at), (left, right - w), (top, bottom - h))
    air = 0.025 * min(w, h)
    inner = [f(side) for f, side in zip((min, min, max, max), zip(*ink))] if ink else [wide / 2, high / 2] * 2
    inner = max(inner[0] - air, left), max(inner[1] - air, top), min(inner[2] + air, right), min(inner[3] + air, bottom)
    along, down = (inner[2] - w, inner[0]), (inner[3] - h, inner[1])
    if along[0] <= along[1] + 1e-6 and down[0] <= down[1] + 1e-6:
        room_x, room_y = (max(along[0], left), min(along[1], right - w)), (max(down[0], top), min(down[1], bottom - h))
        frame, freely = _placed(layout, w, h, weight, room_x, room_y, at), _placed(layout, w, h, weight, (left, right - w), (top, bottom - h), None)
        if layout.paper or _caught(layout, frame, weight) >= STAYS * _caught(layout, freely, weight):
            return _resting(layout, frame, room_x, room_y)
    full_w = max(wide, high * aspect)
    full_h = full_w / aspect
    bleeds_sideways = layout.picture[0] <= left + 1 and layout.picture[2] >= right - 1
    if layout.paper and full_w * full_h <= WIDER * wide * high and not (bleeds_sideways and full_w > wide * 1.04):
        return replace(layout, frame=_with_more_paper(layout, full_w, full_h))
    picture_w, picture_h = layout.picture[2] - layout.picture[0], layout.picture[3] - layout.picture[1]
    part_w = min(picture_w, picture_h * aspect)
    bare = Layout(layout.picture, layout.picture)
    room_x, room_y = (layout.picture[0], layout.picture[2] - part_w), (layout.picture[1], layout.picture[3] - part_w / aspect)
    x0, y0, x1, y1 = part = _placed(bare, part_w, part_w / aspect, weight, room_x, room_y, at)
    window = (x0 - layout.picture[0]) / picture_w, (y0 - layout.picture[1]) / picture_h, (x1 - layout.picture[0]) / picture_w, (y1 - layout.picture[1]) / picture_h
    if composition := set_anew(window):
        full_wide = 1000 / (window[2] - window[0])
        full_high = full_wide * picture_h / picture_w
        x, y = composition["at"][0] - full_wide * window[0], composition["at"][1] - full_high * window[1]
        rests = _resting(bare, part, room_x, room_y)
        return Layout((x, y, x + full_wide, y + full_high), (0, 0, *composition["canvas"]), composition, composition["paper"], rests.at, rests.room, set_anew=True)
    paper = layout.paper or spare_paper
    return replace(layout, paper=paper, frame=_with_more_paper(replace(layout, paper=paper), full_w, full_h))


def _resting(layout: Layout, frame: Box, room_x: tuple[float, float], room_y: tuple[float, float]) -> Layout:
    sides = [(frame[side], *room, frame[side + 2] - frame[side]) for side, room in ((0, room_x), (1, room_y))]
    at = tuple(float((now - low) / (high - low)) if high - low > 1 else 0.5 for now, low, high, _ in sides)
    return replace(layout, frame=frame, at=at, room=tuple(float((high - low) / long) if high - low > 1 else 0 for _, low, high, long in sides))


def _caught(layout: Layout, frame: Box, weight: np.ndarray) -> float:
    rows, columns = weight.shape
    left, top, right, bottom = layout.picture
    x0, x1 = (min(max((side - left) / (right - left), 0), 1) * columns for side in (frame[0], frame[2]))
    y0, y1 = (min(max((side - top) / (bottom - top), 0), 1) * rows for side in (frame[1], frame[3]))
    across = np.clip(np.minimum(np.arange(columns) + 1, x1) - np.maximum(np.arange(columns), x0), 0, 1)
    down = np.clip(np.minimum(np.arange(rows) + 1, y1) - np.maximum(np.arange(rows), y0), 0, 1)
    return float(down @ weight @ across / weight.sum())


def _with_more_paper(layout: Layout, wide: float, high: float) -> Box:
    left, top, right, bottom = layout.frame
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
        return float(places[np.argmax(caught - 0.35 * away - 0.6 * off)])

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
    source = (left - x) * width / pic_w, (top - y) * height / pic_h, (right - x) * width / pic_w, (bottom - y) * height / pic_h
    seen = _read(picture, source, (right - left, bottom - top))
    if layout.paper:
        sheet = np.empty((out_h, out_w, picture.shape[2]), np.uint8)
        sheet[:] = [*(int(layout.paper[at:at + 2], 16) for at in (1, 3, 5)), 255][: picture.shape[2]]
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
