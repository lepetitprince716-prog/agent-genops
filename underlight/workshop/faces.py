"""What a card shows on its envelope: a picture that was really made with it, and what that was made of."""
from __future__ import annotations

from pathlib import Path

from ..hub import Call
from .own_card import FOLDER

_SIZE = (720, 540)


def keep(call: Call, id: str, to: str, start: str = "") -> None:
    folder = call.places.data / FOLDER / id
    for name, file in (("to", to), ("from", start)):
        if file and (call.places.output / file).is_file():
            _cut(call.places.output / file, folder / f"{name}.webp")


def _cut(source: Path, target: Path) -> None:
    """The upper part of a tall picture, where the faces are, and the middle of a wide one."""
    from PIL import Image, ImageOps

    with Image.open(source) as opened:
        picture = ImageOps.exif_transpose(opened)
        if picture.mode in ("RGBA", "LA", "PA"):
            paper = Image.new("RGBA", picture.size, "white")
            paper.alpha_composite(picture.convert("RGBA"))
            picture = paper
        ImageOps.fit(picture.convert("RGB"), _SIZE, centering=(0.5, 0.25)).save(target, "WEBP", quality=86)
