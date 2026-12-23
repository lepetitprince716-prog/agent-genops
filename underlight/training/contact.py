from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..fonts import letters

GROUND, PAPER, INK, FAINT = (24, 24, 26), (38, 38, 41), (236, 234, 228), (128, 126, 122)


@dataclass(frozen=True)
class Tile:
    file: Path | None
    label: str
    faded: bool = False


class Pen:
    """The letters of the desk on a picture, numbers in figures of one width. What none of the faces has, such as a name in another script, comes from the system."""

    def __init__(self, size: int, language: str = "en", heavy: bool = False) -> None:
        self.size, self._made = size, {}
        step = "heavy" if heavy else "pen"
        latin = 1.04 if language[:2] in ("zh", "ja") else 1.0
        held = letters.held()
        self._faces = [(spread, file, scale) for file, spread, scale in (
            ("figures-heavy" if heavy else "figures", letters.spread(letters.DIGITS), latin),
            (f"{step}-latin", letters.spread(held[f"{step}-latin"]), latin),
            *((f"{step}-{known}", letters.spread(held[f"{step}-{known}"]), 1.0) for known in sorted(letters.LANGUAGES, key=lambda known: known != language)),
        )]

    def _runs(self, text: str) -> list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]]:
        runs: list[tuple[str, tuple[str, float]]] = []
        for letter in re.sub(r"\s", " ", text):
            face = next(((file, scale) for spread, file, scale in self._faces if letter in spread or letter == " " and file.endswith("latin")), ("", 1.0))
            if runs and runs[-1][1] == face:
                runs[-1] = (runs[-1][0] + letter, runs[-1][1])
            else:
                runs.append((letter, face))
        return [(part, self._font(*face)) for part, face in runs]

    def _font(self, file: str, scale: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        if file not in self._made:
            self._made[file] = ImageFont.truetype(letters.HERE / "files" / f"{file}.woff2", round(self.size * scale)) if file else _of_the_system(self.size)
        return self._made[file]

    def width(self, text: str) -> float:
        return sum(font.getlength(part) for part, font in self._runs(text))

    def write(self, draw: ImageDraw.ImageDraw, at: tuple[float, float], text: str, fill: tuple[int, int, int]) -> None:
        """`at` is where the line of writing begins."""
        left, base = at
        for part, font in self._runs(text):
            draw.text((left, base), part, font=font, fill=fill, anchor="ls")
            left += font.getlength(part)

    def lines(self, text: str, width: float) -> list[str]:
        """Between words where there are spaces, and never a mark at the beginning of a line where there are none."""
        lines, line = [], ""
        for piece in re.findall(r"\S+\s*" if " " in text else r".[、。，；：！？）」』”’…]*", text):
            if line and self.width((line + piece).rstrip()) > width:
                lines.append(line.rstrip())
                line = ""
            line += piece
        return [*lines, line.rstrip()]


def _of_the_system(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("msyh.ttc", "YuGothM.ttc", "malgun.ttf", "NotoSansCJK-Regular.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def contact(tiles: Sequence[Tile], target: Path, across: int = 5, side: int = 300) -> Path:
    """Pictures side by side, each whole and with its number, so that eyes and AI mean the same one."""
    gap, foot, pen = 12, 44, Pen(26)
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
        pen.write(draw, (left, top + side + 30), tile.label, FAINT if tile.faded else INK)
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
