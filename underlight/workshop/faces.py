"""What a card shows on its envelope: a picture that was really made with it, and what that was made of."""
from __future__ import annotations

from pathlib import Path

from ..cards import shelf
from ..hub import Call, events, jobs, sheets
from .own_card import FOLDER, OwnCard, look_again

_SIZE = (720, 540)
_PAPER = "#F1FBF7"


def keep(call: Call, id: str, to: str, start: str = "", whole: bool = False) -> None:
    """Both by their names in ComfyUI's output folder. `whole` leaves the first as it is, because letters stand at its edges."""
    folder = call.places.data / FOLDER / id
    for name, file in (("to", to), ("from", start)):
        if file and (call.places.output / file).is_file():
            _cut(call.places.output / file, folder / f"{name}.webp", whole and name == "to")


def of_file(call: Call, id: str, file: str) -> None:
    """A workflow that came in a picture brings the best face along."""
    if file and Path(file).is_file():
        _cut(Path(file), call.places.data / FOLDER / id / "to.webp")


@jobs.after
def first_picture(call: Call, sheet: str, version: str) -> None:
    """A card that has nothing to show yet shows the first picture it drew."""
    made = sheets.read(call, sheet).version(version)
    card = shelf.cards().get(made.card)
    if isinstance(card, OwnCard) and "to" not in card.pictures() and made.picture:
        behind = sheets.read(call, sheet).version(made.source).picture if made.source and "picture" in card.takes else ""
        keep(call, card.id, made.picture, behind)
        look_again()
        events.tell("cards", card=card.id)


def _cut(source: Path, target: Path, whole: bool = False) -> None:
    """The upper part of a tall picture, where the faces are, and the middle of a wide one."""
    from PIL import Image, ImageOps

    with Image.open(source) as opened:
        picture = ImageOps.exif_transpose(opened)
        if picture.mode in ("RGBA", "LA", "PA"):
            paper = Image.new("RGBA", picture.size, "white")
            paper.alpha_composite(picture.convert("RGBA"))
            picture = paper
        picture = picture.convert("RGB")
        (ImageOps.pad(picture, _SIZE, color=_PAPER) if whole else ImageOps.fit(picture, _SIZE, centering=(0.5, 0.25))).save(target, "WEBP", quality=86)
