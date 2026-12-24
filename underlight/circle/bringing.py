from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, lying, operation, sheets


@operation(writes=True, draws=True, anew=("file",))
def bring_picture(
    call: Call,
    file: Annotated[str, "Its full path, or only its name as the person says it: then it is looked for where people keep pictures."],
    title: Annotated[str, "What to call the sheet, in the person's words. Empty takes the file's name."] = "",
    sheet: Annotated[str, "Only for a sheet that waits for a picture made elsewhere: it lands there, beside its words."] = "",
) -> Answer:
    """Put a picture from outside on a new sheet, so that one place of it can be changed. The file itself is left alone."""
    path, chosen = _found(call, file)
    from . import pixels

    try:
        picture = pixels.read(path)
    except (OSError, ValueError, SyntaxError):
        raise Trouble("not_a_picture", given=path.name) from None
    if sheet:
        done = _where_it_is_awaited(call, sheet, picture)
        return replace(done, result={**done.result, **chosen})
    paper = sheets.new(call, title or path.stem)
    name = f"underlight/brought-{paper.id}.png"
    target = call.places.output / name
    target.parent.mkdir(parents=True, exist_ok=True)
    pixels.write(target, picture)
    width, height = picture.size
    version = sheets.add(call, paper.id, card="", choice="", state="done", picture=name, pieces=(sheets.Piece(name),), width=width, height=height)
    return Answer({"sheet": paper.id, "version": version.id, "size": f"{width}x{height}", **chosen}, Next("look", {"sheet": paper.id}, call.say("circle.next.look")))


def _where_it_is_awaited(call: Call, sheet: str, picture: Any) -> Answer:
    from ..cards import shelf

    paper = sheets.read(call, sheet)
    its = paper.version() if paper.now else None
    if its is None or its.card not in shelf.cards():
        raise Trouble("waits_for_no_picture")
    done = shelf.card(its.card).take_in(call, paper, its, picture)
    return Answer({"sheet": paper.id, "version": done.id, "size": f"{done.width}x{done.height}"}, Next("look", {"sheet": paper.id}, call.say("circle.next.look")))


def _found(call: Call, file: str) -> tuple[Path, dict[str, str]]:
    """The page only names what was laid into the input folder. The person's own AI and the terminal can read the disk anyway."""
    if call.door != "page":
        return lying.find(call, file, "bring_picture", "file")
    folder = call.places.input.resolve()
    path = (folder / file.strip().strip('"').removesuffix(" [input]")).resolve()
    if not path.is_file() or not path.is_relative_to(folder):
        raise Trouble("no_such_picture", Repair("bring_picture"), given=file)
    return path, {}
