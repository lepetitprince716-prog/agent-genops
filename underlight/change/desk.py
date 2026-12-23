from __future__ import annotations

import hashlib
import re
import shutil
from typing import Annotated, Any

from ..cards import Taken, kind, loadable
from ..hub import Answer, Call, Next, Trouble, operation, sheets, texts
from ..hub.pictures import path_of

_STAYED, _ANEW = 0.05, 0.4


@operation(offline=True)
def what_moved(
    call: Call,
    places: Annotated[dict[str, Any], 'What you want to know about, by name, each as left, top, right, bottom in shares of the picture: {"face": [0.4, 0.1, 0.6, 0.3]}.'] = {},
    sheet: Annotated[str, "Empty: the last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
    beside: Annotated[str, "Compare with this version. Empty: the one it was made from."] = "",
) -> Answer:
    """What became of a picture that was changed, measured and not guessed: whether a face, a window or a hand kept its lines, only has another colour, or was drawn anew. For an AI that sees no pictures too. Say it to the person before they find out."""
    paper = sheets.read(call, sheet)
    after = paper.version(version)
    before = paper.version(beside or after.source or after.id)
    if before.id == after.id:
        raise Trouble("nothing_before", sheet=paper.title)
    from .. import finish, keep
    from .taking_over import told

    boxes = {str(name)[:40]: _box(str(name), box) for name, box in places.items()}
    old, new = _opened(call, paper.id, before.id, after.id)
    moved = keep.moved(old, new)
    found = {name: _said(*moved.within(box)) for name, box in boxes.items()}
    said = {"text": "finish.grown", "before": f"{before.width} x {before.height}", "size": f"{after.width} x {after.height}"} if after.width > before.width and not moved.changed else told(moved, finish.faces(old, call))
    return Answer({
        "sheet": paper.id, "compared": f"{before.id} with {after.id}", "moved": texts.worded(call.language, said), **({"places": found} if found else {}),
        "drawn_anew": f"{(moved.redrawn > 0.5).mean():.0%} of the picture", "other_light_or_colour": f"{(moved.recoloured > 0.5).mean():.0%}",
        "largest": [[round(share, 2) for share in place.box] for place in moved.changed[:4]],
    }, Next("look", {"sheet": paper.id, "version": after.id, "beside": before.id}, call.say("change.next.look")))


@kind("example", as_given=True, on_purpose=True)
def _example(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A second picture that shows how or who: a sheet by its number, `abcd/v2` for one of its versions, or a file. Without one there is none."""
    if not given:
        return Taken()
    picture = _named(call, str(given).strip().strip('"'))
    return Taken({name: picture}, {name: picture}, says="Image 1 is the picture to change. Image 2 only shows what is meant, nothing else of it is taken over.")


def _named(call: Call, given: str) -> str:
    """As ComfyUI names a file: inside its input folder, or with `[output]` behind it."""
    if given.endswith((" [input]", " [output]")):
        return given
    sheet, _, version = given.partition("/")
    if re.fullmatch(r"[a-z0-9]{4}", sheet) and (not version or re.fullmatch(r"v\d+", version)):
        return loadable(call, sheet, version or sheets.read(call, sheet).now)
    folder = call.places.input.resolve()
    path = (folder / given).resolve()
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("no_example", given=given)
    if not path.is_relative_to(folder):
        kept = folder / "underlight" / f"example-{hashlib.sha256(path.read_bytes()).hexdigest()[:12]}{path.suffix.lower()}"
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, kept)
        path = kept
    from PIL import Image

    try:
        with Image.open(path) as opened:
            opened.verify()
    except (OSError, ValueError, SyntaxError):
        raise Trouble("not_a_picture", given=path.name) from None
    return path.relative_to(folder).as_posix()


def _said(redrawn: float, recoloured: float) -> str:
    drawing = "its lines stayed" if redrawn < _STAYED else "partly drawn anew" if redrawn < _ANEW else "drawn anew"
    return drawing + (", another light or colour" if recoloured > _ANEW else ", colour in parts" if recoloured > _STAYED else "")


def _box(name: str, given: Any) -> tuple[float, float, float, float]:
    if not isinstance(given, list) or len(given) != 4 or not all(isinstance(value, (int, float)) and 0 <= value <= 1 for value in given) or given[0] >= given[2] or given[1] >= given[3]:
        raise Trouble("wrong_box", argument=name, given=str(given)[:80])
    return tuple(given)


def _opened(call: Call, sheet: str, first: str, second: str) -> list:
    """Both in the size of the first, and small enough to answer at once."""
    import numpy as np
    from PIL import Image, ImageOps

    pictures = []
    for version in (first, second):
        with Image.open(path_of(call, sheet, version)) as opened:
            picture = ImageOps.exif_transpose(opened).convert("RGB")
        if pictures:
            picture = picture.resize(pictures[0].size, Image.Resampling.LANCZOS)
        else:
            picture.thumbnail((1280, 1280))
        pictures.append(picture)
    return [np.asarray(picture, np.float32) / 255 for picture in pictures]
