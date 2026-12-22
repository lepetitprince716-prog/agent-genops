from __future__ import annotations

import html as markup
import io
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from .browser import Asset, RenderError, open_page
from .fonts import Role, choose
from .render import capture, check_viewport
from .scene import plain_background, read_grid, read_palette

Layout = Literal["vertical", "cover", "event", "card", "behind"]
LAYOUTS: tuple[Layout, ...] = ("vertical", "cover", "event", "card", "behind")
WORDS = ("title", "line", "date", "place", "credit")

_FOLDER = Path(__file__).parent / "layouts"
_KANA = re.compile("[\u3041-\u30ff]")
_CONTROL = re.compile("[\x00-\x09\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]")


@dataclass(frozen=True)
class Block:
    word: str
    colour: str
    contrast: float
    font_px: float
    box: tuple[float, float, float, float]


@dataclass(frozen=True)
class Typeset:
    """`merged` equals the picture wherever `text_layer` is empty, at `picture_box` in the canvas."""

    text_layer: np.ndarray
    merged: np.ndarray
    html: str
    assets: dict[str, Asset] = field(repr=False)
    picture_box: tuple[int, int, int, int]
    blocks: tuple[Block, ...]
    notes: tuple[str, ...]


def _picture(value: np.ndarray) -> np.ndarray:
    picture = np.asarray(value)
    if picture.ndim != 3 or picture.shape[2] != 3 or not np.issubdtype(picture.dtype, np.floating):
        raise ValueError("picture must be a float array of height x width x 3 with values from 0 to 1")
    if min(picture.shape[:2]) < 64:
        raise ValueError("picture must be at least 64 pixels on each side")
    if not np.isfinite(picture).all() or picture.min() < 0 or picture.max() > 1:
        raise ValueError("picture values must be between 0 and 1")
    return picture.astype(np.float32, copy=False)


def _character(value: np.ndarray | None, shape: tuple[int, int]) -> np.ndarray | None:
    if value is None:
        return None
    matte = np.asarray(value)
    if matte.shape != shape or not np.issubdtype(matte.dtype, np.floating):
        raise ValueError(f"character must be a float mask of the picture's size, {shape[1]}x{shape[0]}")
    if not np.isfinite(matte).all() or matte.min() < 0 or matte.max() > 1:
        raise ValueError("character values must be between 0 and 1")
    return matte.astype(np.float32, copy=False)


def _focus(value: tuple[float, float, float, float] | None, shape: tuple[int, int]) -> tuple[float, ...] | None:
    if value is None:
        return None
    left, top, right, bottom = (float(number) for number in value)
    if not (0 <= left < right <= shape[1] and 0 <= top < bottom <= shape[0]):
        raise ValueError("focus is (left, top, right, bottom) in pixels inside the picture")
    return left, top, right, bottom


def _words(words: Mapping[str, str]) -> dict[str, str]:
    unknown = set(words) - set(WORDS)
    if unknown:
        raise ValueError(f"Unknown words: {', '.join(sorted(unknown))}. Use {', '.join(WORDS)}.")
    clean = {name: _CONTROL.sub("", str(words.get(name) or "")).strip() for name in WORDS}
    if not clean["title"]:
        raise ValueError("A title is needed")
    return clean


def _likely_body(face: tuple[float, ...], shape: tuple[int, int]) -> np.ndarray:
    """Without a mask, the area under a face is taken as occupied; weight fades to the sides."""
    left, top, right, bottom = face
    wide, tall = right - left, bottom - top
    rows, columns = np.ogrid[: shape[0], : shape[1]]
    away = np.abs(columns - (left + right) / 2) / (1.7 * wide)
    down = np.clip((rows - top) / tall, 0, 1) * np.clip((bottom + 4.5 * tall - rows) / tall, 0, 1)
    return (0.45 * np.clip(1.5 - away, 0, 1) * down).astype(np.float32)


def _png(pixels: np.ndarray, mode: str) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(np.rint(pixels * 255).astype(np.uint8), mode).save(buffer, "PNG", compress_level=1)
    return buffer.getvalue()


def _hidden_by(character: np.ndarray) -> bytes:
    mask = np.zeros((*character.shape, 4), np.float32)
    mask[..., 3] = 1 - character
    return _png(mask, "RGBA")


def _rgb(colour: str) -> np.ndarray:
    return np.array([int(colour[i : i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def _card_margins(width: int, height: int) -> tuple[int, int]:
    if height >= width * 0.95:
        return round(width * 0.2), round(width * 0.36)
    return round(height * 0.52), 0


def _fill(layout: Layout, values: Mapping[str, str]) -> str:
    return re.sub(
        r"\{\{(\w+)\}\}",
        lambda match: values[match[1]],
        (_FOLDER / f"{layout}.html").read_text(encoding="utf-8"),
    )


def set_type(
    picture: np.ndarray,
    layout: Layout,
    words: Mapping[str, str],
    fonts_dir: str | os.PathLike,
    *,
    focus: tuple[float, float, float, float] | None = None,
    character: np.ndarray | None = None,
    fonts: Mapping[Role, str] | None = None,
    lang: Literal["zh-Hans", "zh-Hant", "ja", "en"] | None = None,
    work_dir: str | os.PathLike | None = None,
    browser: str | os.PathLike | None = None,
    timeout: float = 90.0,
) -> Typeset:
    """Set words over a picture.

    `focus` is a box in pixels that lettering stays off, usually the face. `character` is a
    coverage mask of the figure; the "behind" layout slides its title underneath it. The "card"
    layout adds paper around the picture, so its results are larger than the picture.
    """
    if layout not in LAYOUTS:
        raise ValueError(f"There is no layout {layout!r}. Choose one of: {', '.join(LAYOUTS)}")
    art = _picture(picture)
    height, width = art.shape[:2]
    matte = _character(character, (height, width))
    face = _focus(focus, (height, width))
    text = _words(words)
    folder = Path(fonts_dir)
    if not folder.is_dir():
        raise FileNotFoundError(f"The font folder does not exist: {folder}")
    if fonts and set(fonts) - {"title", "text"}:
        raise ValueError("fonts can name a font for 'title' and for 'text'")
    if lang not in (None, "zh-Hans", "zh-Hant", "ja", "en"):
        raise ValueError("lang must be zh-Hans, zh-Hant, ja or en")
    language = lang or ("ja" if _KANA.search("".join(text.values())) else "zh-Hans")

    palette = read_palette(art)
    if matte is None and (background := plain_background(art)) is not None:
        figure = (np.abs(art - background).max(axis=2) > 0.06).astype(np.float32)
    elif matte is None and face is not None:
        figure = _likely_body(face, (height, width))
    else:
        figure = matte
    left, below = _card_margins(width, height) if layout == "card" else (0, 0)
    canvas = art
    if left or below:
        canvas = np.empty((height + below, width + left, 3), np.float32)
        canvas[:] = _rgb(palette.paper)
        canvas[:height, left:] = art
        if figure is not None:
            figure = np.pad(figure, ((0, below), (left, 0)))
        if face is not None:
            face = (face[0] + left, face[1], face[2] + left, face[3])
    viewport = check_viewport(canvas.shape[1], canvas.shape[0])

    chosen = {
        "title": choose(layout, "title", text["title"] + (text["date"] if layout == "event" else ""),
                        folder, (fonts or {}).get("title"), language),
        "text": choose(layout, "text", "".join(text[name] for name in WORDS[1:]),
                       folder, (fonts or {}).get("text"), language),
    }
    behind = layout == "behind" and matte is not None
    scene = {
        "width": viewport.width,
        "height": viewport.height,
        "left": left,
        "picture_height": height,
        "lang": language,
        "focus": face,
        "behind": behind,
        "palette": {"dark": palette.dark, "light": palette.light, "accents": palette.accents},
        "grid": read_grid(canvas, figure),
    }
    numbers = {
        "width": str(viewport.width), "height": str(viewport.height), "left": str(left), "top": "0",
        "picture_width": str(width), "picture_height": str(height), "paper": palette.paper,
    }
    css = re.sub(
        r"\{\{(\w+)\}\}", lambda match: numbers[match[1]], (_FOLDER / "type.css").read_text(encoding="utf-8")
    )
    page_html = _fill(
        layout,
        {
            **{name: markup.escape(value) for name, value in text.items()},
            **numbers,
            "css": css,
            "script": (_FOLDER / "type.js").read_text(encoding="utf-8"),
            "scene": json.dumps(scene).replace("<", "\\u003c"),
            "lang": language,
            "behind": "behind" if behind else "front",
        },
    )
    assets: dict[str, Asset] = {
        "fonts/title": chosen["title"].path,
        "fonts/text": chosen["text"].path,
        "picture.png": _png(art, "RGB"),
    }
    if behind:
        assets["character.png"] = _hidden_by(matte)

    letters = page_html.replace("<html ", '<html class="letters-only" ', 1)
    with open_page(
        letters, viewport, assets=assets, work_dir=work_dir, browser=browser, timeout=timeout
    ) as page:
        layer, report = capture(page, viewport, transparent=True)

    if not report:
        raise RenderError(f"The {layout} layout did not finish.")
    alpha = layer[..., 3:]
    merged = np.where(alpha > 0, layer[..., :3] * alpha + canvas * (1 - alpha), canvas)
    blocks = tuple(
        Block(item["name"], item["ink"], round(item["contrast"], 2), round(item["size"], 1), tuple(item["box"]))
        for item in report["blocks"]
    )
    notes = [
        f"{choice.name} cannot draw {choice.missing}; a Windows font is used for these characters."
        for choice in chosen.values()
        if choice.missing
    ]
    notes += [
        f"The {block.word} has low contrast against the picture ({block.contrast:.1f} to 1)."
        for block in blocks
        if block.contrast < (2.5 if block.word == "title" else 3.5)
    ]
    notes += [f"The {item['name']} touches the focus box." for item in report["blocks"] if item["onFocus"]]
    if report["broken"]:
        notes.append("The words are too long for this picture; some of them crowd each other or the edge.")
    if behind and report["hidden"] > 0.6:
        notes.append("The figure hides most of one title character; a shorter title or a smaller figure reads better.")
    if layout == "behind" and not behind:
        notes.append("Without a character mask the title lies over the figure.")
    return Typeset(
        layer, merged, page_html, assets, (left, 0, left + width, height), blocks, tuple(notes)
    )
