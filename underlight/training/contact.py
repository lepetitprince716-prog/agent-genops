from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

GROUND, PAPER, INK, FAINT = (24, 24, 26), (38, 38, 41), (236, 234, 228), (128, 126, 122)


@dataclass(frozen=True)
class Tile:
    file: Path | None
    label: str
    faded: bool = False


def letters(size: int) -> ImageFont.ImageFont:
    for name in ("msyh.ttc", "YuGothM.ttc", "malgun.ttf", "NotoSansCJK-Regular.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def contact(tiles: Sequence[Tile], target: Path, across: int = 5, side: int = 300) -> Path:
    """Pictures side by side, each whole and with its number, so that eyes and AI mean the same one."""
    gap, foot, font = 12, 44, letters(26)
    across = min(across, max(1, len(tiles)))
    down = -(-len(tiles) // across)
    sheet = Image.new("RGB", (across * (side + gap) + gap, down * (side + foot + gap) + gap), GROUND)
    draw = ImageDraw.Draw(sheet)
    for place, tile in enumerate(tiles):
        left, top = gap + place % across * (side + gap), gap + place // across * (side + foot + gap)
        draw.rectangle((left, top, left + side - 1, top + side - 1), fill=PAPER)
        if tile.file:
            put(sheet, tile.file, (left, top, side, side))
        if tile.faded:
            here = (left, top, left + side, top + side)
            sheet.paste(Image.blend(sheet.crop(here), Image.new("RGB", (side, side), GROUND), 0.75), here)
        draw.text((left + 4, top + side + 5), fitted(draw, tile.label, font, side - 8), font=font, fill=FAINT if tile.faded else INK)
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target, "JPEG", quality=88)
    return target


def put(sheet: Image.Image, file: Path, box: tuple[int, int, int, int]) -> None:
    left, top, width, height = box
    with Image.open(file) as opened:
        opened.draft("RGB", (width * 2, height * 2))
        image = opened.convert("RGB")
    image.thumbnail((width, height), Image.Resampling.LANCZOS)
    sheet.paste(image, (left + (width - image.width) // 2, top + (height - image.height) // 2))


def fitted(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text + "…"


def wrapped(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    """Between words where there are spaces, anywhere where there are none."""
    lines, line = [], ""
    for piece in text.replace(" ", " \0").split("\0") if " " in text else text:
        if line and draw.textlength((line + piece).rstrip(), font=font) > width:
            lines.append(line.rstrip())
            line = ""
        line += piece
    return [*lines, line.rstrip()]
