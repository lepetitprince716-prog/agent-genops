from __future__ import annotations

import base64
import io
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .browser import Asset, Page, RenderError, open_page
from .faces import Face, faces, voices
from .pages import READY, check_viewport
from .scene import Box, flat_figure, read_scene

ENGINE = Path(__file__).resolve().parents[1] / "desk" / "page" / "lettering"
_MODULES = ("alone.js", "compose.js", "draw.js", "ground.js", "type.js", "words.js")
Composition = Mapping[str, Any]


class NoTypeface(ValueError):
    """Neither a fetched typeface nor one of this computer can write these words."""


@dataclass(frozen=True)
class Letters:
    """The ink of one text, cut out of the canvas at `x`, `y`. `ink` is one flat colour and `cover` says where it lies, from 0 to 255."""

    role: str
    words: str
    ink: str
    cover: np.ndarray
    x: int
    y: int


def told(folder: Path, only_ready: bool = True) -> list[dict[str, Any]]:
    return [{"id": face.id, "voice": face.voice, "scripts": face.scripts, "weight": face.weight, "whole": face.whole, "ours": face.ours, "lacks": face.lacks, "url": f"fonts/{face.id}"} for face in faces() if not only_ready or face.ready(folder)]


def propose(
    picture: np.ndarray, words: str | Mapping[str, str], fonts: Path, *, keep_clear: Sequence[Box] = (), look: str = "", voice: str = "", language: str = "", count: int = 3,
    scene: dict[str, Any] | None = None, timeout: float = 60, work_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Set the words on a float picture in several ways, the best first. Nothing is drawn yet. Until typefaces for the script are fetched, one that the system brings along is used."""
    asked = {
        "scene": scene or read_scene(picture, keep_clear), "words": words, "voices": voices(), "look": look, "voice": voice, "language": language, "count": count,
    }
    with _asked(asked, (1000, 1000), fonts, {}, timeout, work_dir) as page:
        return _spoken(page.evaluate(READY))["compositions"]


def reword(
    picture: np.ndarray, composition: Composition, words: str, fonts: Path, *, keep_clear: Sequence[Box] = (), language: str = "", timeout: float = 60, work_dir: Path | None = None,
) -> dict[str, Any] | None:
    """The same poster with other words: its look, its typeface and its paper stay, and so does the place of every line as long as that is good. None when they do not fit."""
    asked = {"was": dict(composition), "scene": read_scene(picture, keep_clear), "words": words, "voices": voices(), "language": language}
    with _asked(asked, (1000, 1000), fonts, {}, timeout, work_dir) as page:
        return next(iter(_spoken(page.evaluate(READY))["compositions"]), None)


def propose_for(
    tries: Sequence[Mapping[str, Any]], words: Mapping[str, str], fonts: Path, *, voice: str = "", paper: str = "", language: str = "", timeout: float = 60, work_dir: Path | None = None,
) -> tuple[int, dict[str, Any]] | None:
    """The best poster among several parts of a picture, each `{scene, like, sheet}` as `ranked` in `compose.js` takes them with a `cost` of its own, and the number of its part. `paper` is the colour of the paper beside or below it, when that is settled."""
    asked = {"tries": list(tries), "words": words, "voices": voices(), "voice": voice, "paper": paper, "language": language}
    with _asked(asked, (1000, 1000), fonts, {}, timeout, work_dir) as page:
        found = _spoken(page.evaluate(READY))["best"]
    return (found["part"], found["composition"]) if found else None


def _spoken(answer: dict[str, Any]) -> dict[str, Any]:
    if answer.get("no_typeface"):
        raise NoTypeface("This computer has no typeface that can write these words. Get typefaces for them on the desk, or write them in another script.")
    return answer


def letters(composition: Composition, fonts: Path, scale: float, **options: Any) -> list[Letters]:
    """The letters of a composition at `scale` pixels for each of its units, drawn anew from the outlines at any size."""
    return letters_of([composition], fonts, scale, **options)[0]


def letters_of(
    compositions: Sequence[Composition], fonts: Path, scale: float, *, figure: np.ndarray | None = None, timeout: float = 90, work_dir: Path | None = None,
) -> list[list[Letters]]:
    """`letters` of several compositions, out of one browser."""
    sizes = [tuple(math.ceil(side) for side in one["canvas"]) for one in compositions]
    assets: dict[str, Asset] = {}
    if figure is not None and any(block.get("behind") for one in compositions for block in one["blocks"]):
        mask = np.zeros((*figure.shape, 4), np.uint8)
        mask[..., 3] = np.rint((1 - figure) * 255)
        assets["mask.png"] = _png(mask)
    with _asked({"compositions": [*compositions], "mask": bool(assets)}, tuple(map(max, *sizes, (1, 1))), fonts, assets, timeout, work_dir) as page:
        page.call("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
        found = []
        for place, (one, size) in enumerate(zip(compositions, sizes)):
            page.evaluate(f"window.pageReady = set({place})")
            page.evaluate(READY)
            found.append([cut for number, block in enumerate(one["blocks"]) if block["rows"] and (cut := _cut(page, number, block, size, scale))])
        return found


def laid(picture: np.ndarray, composition: Composition, found: Sequence[Letters]) -> np.ndarray:
    """The picture on its paper with the letters on top, as uint8. Where no letter lies, every byte is the picture's own."""
    height, width = picture.shape[:2]
    scale = width / 1000
    canvas_width, canvas_height = canvas_of(composition, width, height)
    left, top = (round(side * scale) for side in composition["at"])
    if (canvas_width, canvas_height) == (width, height):
        whole = picture[..., :3].copy()
    else:
        whole = np.empty((canvas_height, canvas_width, 3), np.uint8)
        whole[:] = _rgb(composition["paper"])
        whole[top:top + height, left:left + width] = picture[..., :3]
    for one in found:
        lay_over(whole, one)
    return whole


def canvas_of(composition: Composition, width: int, height: int) -> tuple[int, int]:
    wide, high = composition["canvas"]
    return round(wide * width / 1000), height + round((high - composition["tall"]) * width / 1000)


def lay_over(whole: np.ndarray, one: Letters) -> None:
    height, width = whole.shape[:2]
    left, top, right, bottom = max(one.x, 0), max(one.y, 0), min(one.x + one.cover.shape[1], width), min(one.y + one.cover.shape[0], height)
    if right <= left or bottom <= top:
        return
    cover = one.cover[top - one.y:bottom - one.y, left - one.x:right - one.x, None].astype(np.uint32)
    under = whole[top:bottom, left:right].astype(np.uint32)
    whole[top:bottom, left:right] = (under * (255 - cover) + _rgb(one.ink).astype(np.uint32) * cover + 127) // 255


def _rgb(colour: str) -> np.ndarray:
    return np.array([int(colour[at:at + 2], 16) for at in (1, 3, 5)], np.uint8)


def _asked(asked: dict[str, Any], size: tuple[int, int], fonts: Path, more: Mapping[str, Asset], timeout: float, work_dir: Path | None):
    said = json.dumps({**asked, "faces": told(fonts)}, ensure_ascii=False).replace("<", "\\u003c")
    page = f'<!doctype html><meta charset="utf-8"><style>body{{margin:0}}</style><div id="place"></div><script type="application/json" id="asked">{said}</script><script type="module" src="alone.js"></script>'
    ready: list[Face] = [face for face in faces() if face.ready(fonts)]
    assets: dict[str, Asset] = {**{name: ENGINE / name for name in _MODULES}, **{f"fonts/{face.id}": face.path(fonts) for face in ready}, **more}
    return open_page(page, check_viewport(*size), assets=assets, work_dir=work_dir, browser=None, timeout=timeout)


def _cut(page: Page, number: int, block: Mapping[str, Any], size: tuple[int, int], scale: float) -> Letters | None:
    box = page.evaluate(
        "(() => { const all = [...document.querySelectorAll('.letters')]; all.forEach((one, n) => { one.style.visibility = n === %d ? 'visible' : 'hidden' });"
        " const boxes = [...all[%d].children].map(row => row.getBoundingClientRect());"
        " return [Math.min(...boxes.map(b => b.left)), Math.min(...boxes.map(b => b.top)), Math.max(...boxes.map(b => b.right)), Math.max(...boxes.map(b => b.bottom))] })()" % (number, number)
    )
    # Swashes and descenders reach outside the line's own box.
    spare = max(row["size"] for row in block["rows"]) * 0.35
    left, top = (max(0, math.floor((side - spare) * scale)) for side in box[:2])
    right, bottom = (min(math.ceil(side * scale), math.ceil((end + spare) * scale)) for side, end in zip(size, box[2:]))
    if right <= left or bottom <= top:
        return None
    clip = {"x": left / scale, "y": top / scale, "width": (right - left) / scale, "height": (bottom - top) / scale, "scale": scale}
    shot = page.call("Page.captureScreenshot", format="png", optimizeForSpeed=True, clip=clip, captureBeyondViewport=True)
    with Image.open(io.BytesIO(base64.b64decode(shot["data"]))) as image:
        cover = np.asarray(image.convert("RGBA").getchannel("A"))
    if abs(cover.shape[0] - (bottom - top)) > 1 or abs(cover.shape[1] - (right - left)) > 1:
        raise RenderError(f"The browser returned {cover.shape[1]}x{cover.shape[0]} pixels instead of {right - left}x{bottom - top}.")
    return Letters(block["role"], block["words"], block["ink"], cover, left, top)


def _png(pixels: np.ndarray) -> bytes:
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, "PNG", compress_level=1)
    return out.getvalue()
