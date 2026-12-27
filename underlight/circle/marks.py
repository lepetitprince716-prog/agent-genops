"""A mark: the marked place together with the picture it was made on, kept as one small picture whose see-through part is the place.

That is how ComfyUI's own mask editor keeps a mask, so a mark can be opened and changed there, and one changed there works here.
"""
from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from ..hub import Call, Repair, Trouble
from . import area

FOLDER = "underlight"
LONGEST_SIDE = 2048
_NAME = re.compile(rf"{FOLDER}/([a-z0-9]+)-(v\d+)-[0-9a-f]{{8}}\.png")
_TINT = (255, 40, 90)


def from_boxes(width: int, height: int, change: list[list[float]], keep: list[list[float]]) -> np.ndarray:
    """Boxes as shares of the picture: left, top, right, bottom. What is kept wins over what may change."""
    marked = np.zeros((height, width), bool)
    for boxes, value in ((change, True), (keep, False)):
        for left, top, right, bottom in boxes:
            marked[round(top * height) : max(round(bottom * height), round(top * height) + 1), round(left * width) : max(round(right * width), round(left * width) + 1)] = value
    return marked


def from_drawing(png: bytes) -> np.ndarray:
    """What the page sends: a picture that is solid where the person marked it and see-through elsewhere."""
    with Image.open(io.BytesIO(png)) as drawn:
        return np.asarray(drawn.convert("RGBA").getchannel("A")) > 127


def keep(call: Call, sheet: str, version: str, picture: Image.Image, marked: np.ndarray, kept: np.ndarray | None = None) -> str:
    """Write the mark down and give its name, the way `LoadImage` takes it. What was marked out is a trace less solid than the rest."""
    if not marked.any():
        raise Trouble("nothing_marked", Repair("mark_place", {"sheet": sheet, "version": version}))
    small = picture.convert("RGB")
    small.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    solid = np.where(area.of(marked.astype(np.float32), *small.size), 0, 255)
    if kept is not None:
        solid[area.of(kept.astype(np.float32), *small.size) & (solid > 0)] = round(255 * (1 - area.KEPT))
    clear = Image.fromarray(solid.astype(np.uint8))
    small.putalpha(clear)
    name = f"{FOLDER}/{sheet}-{version}-{hashlib.sha256(clear.tobytes()).hexdigest()[:8]}.png"
    path = call.places.input / name
    path.parent.mkdir(parents=True, exist_ok=True)
    small.save(path)
    return name


def made_on(name: str) -> tuple[str, str] | None:
    """The sheet and the version a mark was made on. One that was changed in ComfyUI's mask editor has a name that does not say."""
    found = _NAME.fullmatch(name)
    return (found[1], found[2]) if found else None


def newest(call: Call, sheet: str, version: str) -> str:
    """The mark made last on this version, for somebody who made one and forgot to hand it on. Empty: there is none."""
    known = [path for path in (call.places.input / FOLDER).glob(f"{sheet}-{version}-*.png") if _NAME.fullmatch(f"{FOLDER}/{path.name}")]
    return f"{FOLDER}/{max(known, key=lambda path: path.stat().st_mtime_ns).name}" if known else ""


def file(call: Call, name: str) -> Path:
    root = call.places.input.resolve()
    path = (root / name.removesuffix(" [input]")).resolve()
    if not name or not path.is_relative_to(root) or not path.is_file():
        raise Trouble("unknown_mark", Repair("mark_place"), given=name)
    return path


def read(call: Call, name: str) -> np.ndarray:
    with Image.open(file(call, name)) as mark:
        return np.asarray(mark.convert("RGBA").getchannel("A")) < 128


def shown(picture: Image.Image, marked: np.ndarray) -> Image.Image:
    """The picture with the place that will change tinted and outlined, for somebody who has to say yes to it."""
    picture = picture.convert("RGB")
    picture.thumbnail((1024, 1024))
    place = area.of(marked.astype(np.float32), *picture.size)
    rim = np.asarray(Image.fromarray(place).convert("L").filter(ImageFilter.MaxFilter(5))) > 0
    strength = np.where(place, 110, np.where(rim, 255, 0)).astype(np.uint8)
    return Image.composite(Image.new("RGB", picture.size, _TINT), picture, Image.fromarray(strength))
