from __future__ import annotations

import base64
import binascii
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any
from urllib.parse import quote

from ..cards import Taken, kind, loadable, on_top, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, operation, path_of, sheets
from ..models import missing, size_to_fetch, suits

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

_SHEET = "Empty: your last one."
_VERSION = "Empty: the one on top."
_TOO_MUCH = 0.8


@operation(writes=True, far=True)
def mark_place(
    call: Call,
    change: Annotated[list[list[float]], "Boxes around what may change, a little larger than the thing: [left, top, right, bottom], shares of the picture from 0 to 1."],
    keep: Annotated[list[list[float]], "Boxes inside them that must stay as they are, such as a face or a hand."] = [],
    sheet: Annotated[str, _SHEET] = "",
    version: Annotated[str, _VERSION] = "",
) -> Answer:
    """Mark the place of a picture that should change. You alone see it tinted. Look at the picture first, with part to be exact."""
    paper, found, picture = _picture(call, sheet, version)
    from . import marks

    keep = _boxes("keep", keep)
    marked = marks.from_boxes(*picture.size, _boxes("change", change), keep)
    return _marked(call, paper.id, found.id, picture, marked, marks.from_boxes(*picture.size, keep, []))


@operation(doors=("page",), writes=True, far=True)
def mark_drawn(call: Call, drawing: Annotated[str, "A PNG as a data address: solid where the person marked, see-through elsewhere."], sheet: Annotated[str, _SHEET] = "", version: Annotated[str, _VERSION] = "") -> Answer:
    """Keep the place a person circled or painted on the page."""
    from . import marks

    paper, found, picture = _picture(call, sheet, version)
    try:
        marked = marks.from_drawing(base64.b64decode(drawing.partition(",")[2], validate=True))
    except (binascii.Error, OSError, ValueError):
        raise Trouble("wrong_argument", argument="drawing", wanted="a PNG", given=drawing[:40]) from None
    return _marked(call, paper.id, found.id, picture, marked)


@operation(doors=("page",))
def ways_to_change(call: Call, sheet: Annotated[str, _SHEET] = "", version: Annotated[str, _VERSION] = "") -> Answer:
    """The models that can change a marked place, with the time each takes here or what it would still have to fetch."""
    paper = sheets.read(call, sheet)
    return Answer({"ways": _ways(call, paper.version(version) if version else on_top(paper))})


def _ways(call: Call, version: sheets.Version) -> list[dict[str, Any]]:
    card = shelf.card("circle_it")
    stands = card.like(version) or suits(call, card.choices)
    told = []
    for choice, known in zip(card.choices, shelf.told(call, card)["models"]):
        absent = missing(call, choice.model)
        time = "" if absent else known["time"] if known.get("seconds") else call.say("circle.way.unknown")
        told.append({"id": choice.id, "name": known["name"], "time": time, "here": not absent, "fetch": size_to_fetch(call, choice.model) if absent else "", "takes_away": bool(choice.gone), "stands": choice == stands, "denoise": "denoise" in card.recipe(choice)["bind"]})
    return told


@kind("mark", as_given=True)
def _taken(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A mark brings its picture with it: the version it was made on, however many came after."""
    from . import marks

    fresh = {}
    if not given and call.door != "page" and (given := marks.newest(call, paper.id, on_top(paper).id)):
        fresh = {name: given}
    if not given:
        raise Trouble("mark_missing", Repair("mark_place", {"sheet": paper.id}))
    marks.file(call, str(given))
    made_on = _made_on(paper, str(given))
    version = paper.version(made_on) if made_on else on_top(paper)
    return Taken({name: given}, {name: given, "picture": loadable(call, paper.id, version.id)}, version.id, (version.width, version.height), tells=fresh)


def _made_on(paper: sheets.Sheet, mark: str) -> str:
    """The version a mark belongs to. One changed in ComfyUI's mask editor has a name that does not say, but the try it was used for does."""
    from . import marks

    said = marks.made_on(mark)
    if said and said[0] == paper.id:
        return said[1]
    return next((version.source for version in reversed(paper.versions) if version.settings.get("mark") == mark), "")


def _picture(call: Call, sheet: str, version: str) -> tuple[sheets.Sheet, sheets.Version, Image.Image]:
    from PIL import Image, ImageOps

    paper = sheets.read(call, sheet)
    found = paper.version(version) if version else on_top(paper)
    with Image.open(path_of(call, paper.id, found.id)) as opened:
        picture = ImageOps.exif_transpose(opened)
    if picture.mode in ("I", "I;16"):  # grey of 16 bits, and Pillow would make everything above 255 white
        picture = picture.point(lambda value: value / 256)
    return paper, found, picture.convert("RGB")


def _marked(call: Call, sheet: str, version: str, picture: Image.Image, marked: np.ndarray, kept: np.ndarray | None = None) -> Answer:
    import folder_paths
    import numpy as np

    from . import area, marks

    name = marks.keep(call, sheet, version, picture, marked, kept)
    place = area.of(marks.read(call, name).astype(np.float32), *picture.size)
    seen = Path(name).stem + ".jpg"
    folder = Path(folder_paths.get_temp_directory())
    folder.mkdir(parents=True, exist_ok=True)
    marks.shown(picture, place).save(folder / seen, quality=88)
    share = float(place.mean())
    told = {
        "mark": name, "sheet": sheet, "version": version, "share_of_picture": round(share, 3), "you_see": call.say("circle.you_see"),
        "note": call.say("circle.nearly_everything") if share > _TOO_MUCH else "",
        "pictures": [{"path": f"/api/view?filename={quote(seen)}&type=temp"}],
    }
    given = {"card": "circle_it", "sheet": sheet, "settings": {"mark": name}}
    if call.door != "page":
        given["model"] = "..."
        ways = _ways(call, sheets.read(call, sheet).version(version))
        told |= {"models": [{name: way[name] for name in ("id", "name", "time")} for way in ways], "which_model": call.say("circle.which_model")}
    return Answer(told, Next("make", given, call.say("circle.next.make")))


def _boxes(argument: str, given: list[Any]) -> list[list[float]]:
    boxes = [given] if given and all(isinstance(value, (int, float)) for value in given) else given
    for box in boxes:
        if not isinstance(box, list) or len(box) != 4 or not all(isinstance(value, (int, float)) and 0 <= value <= 1 for value in box) or box[0] >= box[2] or box[1] >= box[3]:
            raise Trouble("wrong_box", argument=argument, given=str(box)[:80])
    return boxes
