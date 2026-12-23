from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from ..cards import Taken, first_part, kind, loadable, on_top, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, operation, sheets
from ..hub.pictures import path_of
from ..light.desk import before_lamps
from ..models import missing, size_to_fetch

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np
    from PIL import Image

    from .things import Found, Thing

CARD = "into_layers"
_LOOK = ("picture", "network", "depth_model", "depth", "find")
_LONGEST = 1600
_TINTS = ((255, 40, 90), (40, 170, 255), (255, 190, 0), (60, 200, 90), (170, 90, 255), (255, 120, 30), (0, 200, 200), (240, 90, 200))


@operation()
def find_layers(
    call: Call,
    things: Annotated[list[dict[str, Any]], "What should lie on a layer of its own: {name, box}. name in the person's language, box a little larger than the thing: [left, top, right, bottom], shares of the picture from 0 to 1. Empty: what stands out by itself."] = [],
    sheet: Annotated[str, "Empty: your last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
    wait: Annotated[bool, "Stay until they are found."] = True,
) -> Answer:
    """See which things of a picture come apart into layers, from the front to the back, before it is done. Look at the picture first, name every thing a person would want to move, and give a box for each."""
    from ..circle import marks

    paper = sheets.read(call, sheet)
    found = before_lamps(paper, paper.version(version) if version else on_top(paper))
    wanted = _read(things, paper.id)
    from . import store
    from .things import written

    file, given = path_of(call, paper.id, found.id), written(wanted) if wanted else ""
    key = store.key_of(file, given, [marks.file(call, one.mark) for one in wanted if one.mark])
    kept, values = store.path_of(call.places.data, key), {"picture": loadable(call, paper.id, found.id), "things": given}
    told: dict[str, Any] = {"sheet": paper.id, "version": found.id, "fetch": _fetch(call)}
    if not first_part.ready(call, CARD, _LOOK, values, kept, call.patience if wait else 0, lambda: _nothing(paper.id)):
        return Answer({**told, "ready": False, "things": []}, Next("find_layers", {"things": things, "sheet": paper.id, "version": found.id}, call.say("apart.next.again")))
    seen = store.read(call.places.data, key) or []
    if not seen:
        raise _nothing(paper.id)
    faces = _faces(call, file) if not wanted else []
    its = [{**one.thing.told(), "name": one.thing.name or _name(call, one, faces, number)} for number, one in enumerate(seen, 1)]
    if call.door == "page":
        return Answer({**told, "ready": True, "things": [{**one, "cover": address} for one, address in zip(its, _covers(key, seen))]})
    names = {one.thing.name for one in seen}
    if lost := [one.name for one in wanted if one.name and one.name not in names]:
        told["not_found"] = lost
    told |= {"ready": True, "things": [{"number": number, **one} for number, one in enumerate(its, 1)], "you_see": call.say("apart.you_see"), "pictures": [{"path": _shown(file, seen)}]}
    return Answer(told, Next("make", {"card": CARD, "sheet": paper.id, "settings": {"picture": found.id, "things": its}}, call.say("apart.next.make")))


@operation(doors=("page",))
def take_layers(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """The layers of a picture that was taken apart, from the back to the front, each as a picture of its own with its place."""
    from PIL import Image

    from ..layers import read_psd

    paper = sheets.read(call, sheet)
    its = paper.version(version)
    file = next((call.places.output / piece.file for piece in its.pieces if piece.file.lower().endswith(".psd")), None)
    if file is None or not file.is_file():
        raise Trouble("picture_gone", Repair("draw_again", {"sheet": sheet, "version": version}), sheet=paper.title)
    whole = read_psd(file)
    width, height = whole.size
    mark = hashlib.sha256(f"{file} {file.stat().st_mtime_ns}".encode()).hexdigest()[:16]
    layers = [
        {
            "name": layer.name, "picture": _lent(f"underlight-layer-{mark}-{number}.png", lambda: Image.fromarray(layer.pixels)),
            **({} if layer.blend == "normal" else {"blend": layer.blend}),
            "box": [layer.x / width, layer.y / height, layer.pixels.shape[1] / width, layer.pixels.shape[0] / height],
        }
        for number, layer in enumerate(map(_one, whole.layers))
    ]
    return Answer({"layers": layers})


def _one(node: Any) -> Any:
    """A folder of colour and lines as one layer, for somebody who pushes it about."""
    import numpy as np

    from ..layers import Group, Layer, flatten

    if not isinstance(node, Group):
        return node
    colour = node.children[0]
    moved = [Layer(child.name, child.pixels, child.x - colour.x, child.y - colour.y, clipped=child.clipped) for child in node.children]
    return Layer(node.name, flatten(moved, (colour.pixels.shape[1], colour.pixels.shape[0])).astype(np.float32), colour.x, colour.y)


def _back(found: dict[str, Any]) -> list[dict[str, Any]] | None:
    from . import things

    try:
        return [one.told() for one in things.read(found["things"])]
    except (KeyError, TypeError, ValueError):
        return None


def _in_words(call: Call, given: Any) -> str:
    from . import things

    return call.say("apart.and").join(one.name for one in things.read(given) if one.name)


@kind("before_light")
def _before_light(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A picture somebody set a lamp in is taken apart as it was before. Its light and shade become layers of their own."""
    version = paper.version(str(given)) if given else on_top(paper)
    plain = before_lamps(paper, version)
    if plain is not version and _is_clear(path_of(call, paper.id, version.id)):
        plain = version
    lit = loadable(call, paper.id, version.id) if plain is not version else ""
    return Taken({name: version.id}, {name: loadable(call, paper.id, plain.id), "lit": lit}, version.id, (version.width, version.height))


def _is_clear(file: Path) -> bool:
    """Light that lies above a see-through place would make it solid."""
    from PIL import Image

    with Image.open(file) as opened:
        return opened.has_transparency_data


@kind("things", in_picture=True, back=_back, words=_in_words)
def _things(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The things somebody chose, or everything that stands out by itself."""
    from ..circle import marks
    from .things import written

    chosen = _read(given or [], paper.id)
    for one in chosen:
        if one.mark:
            marks.file(call, one.mark)
    return Taken({name: [one.told() for one in chosen]}, {name: written(chosen) if chosen else "", "language": call.language})


def _read(given: Any, sheet: str) -> list[Thing]:
    from . import things

    try:
        return things.read(given)
    except ValueError as wrong:
        raise Trouble("wrong_things", Repair("find_layers", {"sheet": sheet}), why=str(wrong)) from None


def _nothing(sheet: str) -> Trouble:
    return Trouble("no_things", Repair("mark_place", {"sheet": sheet}))


def _fetch(call: Call) -> str:
    choice = shelf.card(CARD).choices[0]
    return size_to_fetch(call, choice.model) if missing(call, choice.model) else ""


def _faces(call: Call, file: Path) -> list[tuple[float, float, float, float]]:
    from ..circle import pixels
    from ..finish import faces

    return faces(pixels.read(file).shares(), call) or []


def _name(call: Call, one: Found, faces: list[tuple[float, float, float, float]], number: int) -> str:
    """A face says that it is somebody. What else a thing is, only somebody who looks can say."""
    height, width = one.cover.shape
    inside = sum(one.cover[round((top + bottom) / 2 * (height - 1)), round((left + right) / 2 * (width - 1))] > 0.5 for left, top, right, bottom in faces)
    if inside:
        return call.say("apart.figure" if inside == 1 else "apart.figures")
    return f"{call.say('apart.thing')} {number}"


def _covers(key: str, seen: list[Found]) -> list[str]:
    """How far each thing reaches: solid where it is, see-through elsewhere."""
    import numpy as np
    from PIL import Image

    def drawn(cover: np.ndarray) -> Image.Image:
        alpha = Image.fromarray(np.rint(cover * 255).astype(np.uint8))
        alpha.thumbnail((_LONGEST, _LONGEST))
        black = Image.new("LA", alpha.size)
        black.putalpha(alpha)
        return black

    return [_lent(f"underlight-cover-{key}-{number}.png", lambda: drawn(one.cover)) for number, one in enumerate(seen)]


def _lent(name: str, made: Callable[[], Image.Image]) -> str:
    """The address of a picture that only the page or an AI looks at. ComfyUI clears its folder away when it starts."""
    import folder_paths

    path = Path(folder_paths.get_temp_directory()) / name
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        made().save(path, **({"quality": 88} if path.suffix == ".jpg" else {"compress_level": 1}))
    return f"/view?filename={name}&type=temp"


def _shown(file: Path, seen: list[Found]) -> str:
    """The picture with every thing in a colour of its own and its number, for an AI that has to choose."""
    import numpy as np
    from PIL import Image, ImageDraw

    from ..circle import pixels

    colours = pixels.read(file).shares()
    for tint, one in reversed([*zip(_TINTS, seen)]):
        share = one.cover[..., None] * 0.45
        colours = colours * (1 - share) + np.array(tint, np.float32) / 255 * share
    small = Image.fromarray(np.rint(colours * 255).astype(np.uint8))
    small.thumbnail((1280, 1280))
    pen, letters = ImageDraw.Draw(small), max(small.size) // 30
    for number, one in enumerate(seen, 1):
        rows, columns = np.nonzero(one.cover[::8, ::8] > 0.5)
        if len(rows):
            at = (float(np.median(columns)) * 8 / one.cover.shape[1] * small.width, float(np.median(rows)) * 8 / one.cover.shape[0] * small.height)
            pen.text(at, str(number), fill=(255, 255, 255), font_size=letters, stroke_width=4, stroke_fill=(20, 30, 34), anchor="mm")
    return _lent(f"underlight-things-{hashlib.sha256(small.tobytes()).hexdigest()[:12]}.jpg", lambda: small)
