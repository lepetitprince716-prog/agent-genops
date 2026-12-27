from __future__ import annotations

import re
import secrets
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..cards import drawing, picking, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, parsing, sheets
from . import away, picture_file, sharing
from .finding import asks_for_words
from .gallery import Picture, gallery
from .library import Thing, library
from .on_sheets import with_sheet

Deed = Literal["again", "carry_on", "share", "put_away", "bring_back"]


def _asks(call: Call, id: str, do: Deed, with_words: bool = False, **_: Any) -> dict[str, Any] | None:
    if do == "bring_back":
        return None
    thing = the(call, id)
    # The person reads this in the language of the page, whichever one the asking AI speaks.
    if do == "put_away":
        return {"what": {"text": "drawers.ask.put_away_picture"} if isinstance(thing, Picture) else {"text": "drawers.ask.put_away", "name": thing.title}}
    return asks_for_words(call, thing) if isinstance(thing, Picture) and (do in ("again", "carry_on") or do == "share" and with_words) else None


@operation(writes=True, asks=_asks)
def use_thing(
    call: Call,
    id: Annotated[str, "Its id from find_things."],
    do: Annotated[Deed, "again: draw a picture once more. carry_on: lay it on the desk to go on from there. share: a copy without anything private in it. put_away, bring_back: nothing is ever deleted."],
    same: Annotated[bool, "again: exactly the same picture instead of another try."] = False,
    with_words: Annotated[bool, "share: write into the copy how it was made. The person's idea and private names stay out."] = False,
    anyway: Annotated[bool, "put_away: although a sheet uses it."] = False,
) -> Answer:
    """Do something with a thing that find_things found."""
    if do == "bring_back":
        note = away.bring_back(call, id)
        _look_again(call)
        if note["kind"] == "picture":
            sheets.went_or_came(call, Path(note["moves"][0][0]).relative_to(call.places.output).as_posix())
        return Answer({"back": away.called(note)})
    thing = the(call, id)
    if do == "put_away":
        note = away.put_away(call, thing, anyway)
        _look_again(call)
        if isinstance(thing, Picture):
            sheets.went_or_came(call, thing.file)
        return Answer({"away": note["id"], "name": away.called(note)}, Next("use_thing", {"id": note["id"], "do": "bring_back"}, call.say("drawers.next.bring_back")))
    if not isinstance(thing, Picture):
        raise Trouble("only_for_pictures", name=thing.title)
    if do == "share":
        return Answer(sharing.share(call, thing, with_words))
    return again(call, thing, same) if do == "again" else carry_on(call, thing)


def the(call: Call, id: str) -> Thing | Picture:
    if picture := gallery(call).find(id):
        return with_sheet(call, picture)
    lib = library(call)
    if thing := lib.find(call, "style", id) or lib.find(call, "base", id):
        return thing
    raise Trouble("unknown_thing", given=id)


def again(call: Call, picture: Picture, same: bool) -> Answer:
    known = picture.memory
    if known and known.made_by == "desk" and known.card in shelf.cards():
        card = shelf.card(known.card)
        choice = card.choice(known.choice)
        names = {*(control.id for control in card.controls), *(dial.id for dial in choice.dials), *card.takes}
        settings = {**{name: value for name, value in known.settings.items() if name in names}, "styles": list(known.styles), "base": ""}
        if "seed" in names:
            settings["seed"] = known.seed if same and known.seed is not None else secrets.randbelow(2**48)
        if known.base and re.split(r"[\\/]", known.base)[-1] not in str(card.graph(choice, {})):
            settings["base"] = known.base
        given = {
            "idea": known.idea, "prompt": known.words, "added": known.added, "card": known.card, "model": known.choice, "settings": settings,
            "sheet": _sheet_of(call, picture) or "", "written_by": known.written_by,
        }
        return drawing.draw(call, given, known.touched)
    texts = picture_file.read(picture.path).texts
    try:
        graph, canvas = parsing.parsed(texts["prompt"]), parsing.parsed(texts.get("workflow", "null"))
    except (KeyError, ValueError):
        graph = canvas = None
    if not (isinstance(graph, dict) and graph and all(isinstance(node, dict) and isinstance(node.get("class_type"), str) and isinstance(node.get("inputs"), dict) for node in graph.values())):
        raise Trouble("does_not_say_how", Repair("use_thing", {"id": picture.id, "do": "carry_on"}))
    canvas = canvas if isinstance(canvas, dict) else None
    seed = known.seed if known else None
    if not same:
        seed = secrets.randbelow(2**48)
        for node in graph.values():
            node["inputs"].update({name: seed for name in ("seed", "noise_seed") if isinstance(node["inputs"].get(name), int)})
    paper = sheets.new(call, _title(call, picture))
    version = sheets.add(call, paper.id, card="", choice="", prompt=known.words if known else "", settings={"seed": seed})
    jobs.start(call, graph, paper.id, version.id, canvas=canvas)
    return Answer({"sheet": paper.id, "version": version.id}, Next("wait", {"id": paper.id}, call.say("cards.next.wait")))


def carry_on(call: Call, picture: Picture) -> Answer:
    """Lay the picture on top of a sheet. The next thing the person asks for starts from it."""
    known = picture.memory
    if sheet := _sheet_of(call, picture):
        paper = sheets.read(call, sheet)
        many = paper.version(known.version)
        version = many.id
        files = [piece.file for piece in picking.pictures(many)]
        if len(files) > 1 and picture.file in files:
            version = picking.lay(call, paper, many, files.index(picture.file) + 1).id
        else:
            sheets.update(call, sheet, lambda paper: replace(paper, now=version))
    else:
        sheet = sheets.new(call, _title(call, picture)).id
        settings = {**known.settings, "seed": known.seed, "styles": list(known.styles)} if known and known.made_by == "desk" else {}
        version = sheets.add(
            call, sheet, card=known.card if known and known.card in shelf.cards() else "", choice=known.choice if known else "", idea=known.idea if known else "", prompt=known.words if known else "",
            written_by=known.written_by if known else "", settings={name: value for name, value in settings.items() if value}, state="done", picture=picture.file, width=picture.width, height=picture.height,
            pieces=(sheets.Piece(picture.file),),
        ).id
    return Answer({"sheet": sheet, "version": version}, Next("read_sheet", {"sheet": sheet}, call.say("drawers.next.read_sheet")))


def _sheet_of(call: Call, picture: Picture) -> str:
    """The sheet this picture still lies on."""
    if not picture.memory or not picture.memory.sheet:
        return ""
    try:
        version = sheets.read(call, picture.memory.sheet).version(picture.memory.version)
    except Trouble:
        return ""
    return picture.memory.sheet if picture.file in (version.picture, *(piece.file for piece in version.pieces)) else ""


def _title(call: Call, picture: Picture) -> str:
    known = picture.memory
    return (known.idea or known.words if known else "") or call.say("drawers.a_picture")


def _look_again(call: Call) -> None:
    library(call).look_again()
    gallery(call).look_again()
