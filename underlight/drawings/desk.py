from __future__ import annotations

import json
import logging
import re
import shutil
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from ..cards import Taken, kind, loadable, on_top, shelf
from ..change import named
from ..hub import Answer, Call, Next, Repair, Trouble, lying, operation, path_of, sheets
from . import chart

CARD, LINES = "flat_colours", "picture_to_lines"
_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_NUMBERED = 60
log = logging.getLogger("underlight")


@kind("drawing")
def _drawing(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The lines under the colours. A picture that is coloured already is coloured again from its own lines."""
    version = paper.version(str(given)) if given else on_top(paper)
    while version.card == CARD and version.source:
        version = paper.version(version.source)
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height))


@kind("traced")
def _traced(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A picture to draw lines after, and which way suits it. Lines that were drawn here are drawn again from their picture."""
    version = _pictured(paper, paper.version(str(given)) if given else on_top(paper), bool(given))
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height), choice=_way(call, paper.id, version.id))


@operation(doors=("page",))
def way_to_lines(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """Which way to lines suits a picture, when nobody says so."""
    paper = sheets.read(call, sheet)
    return Answer({"model": _way(call, sheet, _pictured(paper, paper.version(version)).id)})


def _pictured(paper: sheets.Sheet, version: sheets.Version, named: bool = False) -> sheets.Version:
    while not named and version.card == LINES and version.source:
        version = paper.version(version.source)
    return version


def _way(call: Call, sheet: str, version: str) -> str:
    """Only a drawing in lines has lines of its own. Whatever is full of colour, a photo, a painting or a coloured drawing, is drawn anew where the model for it lies, and traced where it does not."""
    from ..models import RUNS, fit, missing

    path = path_of(call, sheet, version)
    if _in_lines(path, path.stat().st_mtime_ns):
        return "drawn"
    redraws = shelf.card(LINES).choice("klein").model
    return "klein" if fit(call, redraws) in RUNS and not missing(call, redraws) else "photo"


@lru_cache(maxsize=64)
def _in_lines(path: Path, changed: int) -> bool:
    from ..trace import are_lines
    from . import files

    found = files.drawing(path)
    return found is not None and are_lines(found.marks)


@kind("palette")
def _palette(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The only colours that may be used: written out, or taken from the picture on another sheet."""
    if not given:
        return Taken()
    said = given if isinstance(given, str) else " ".join(map(str, given))
    found = _HEX.findall(said)
    if not found:
        sheet, _, version = said.strip().partition("/")
        found = _colours_of(path_of(call, sheet, version))
    return Taken({name: " ".join(found)}, {name: " ".join(found)})


@kind("coloured", as_given=True)
def _coloured(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A picture that gives its colours to the drawing: a sheet by its number, `abcd/v2` for one of its versions, or a file."""
    if not given:
        return Taken()
    picture = named(call, str(given).strip().strip('"'))
    return Taken({name: picture}, {name: picture}, choice="picture")


@kind("areas")
def _areas(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    return Taken({name: str(given)}, {name: str(given)}) if given else Taken()


@kind("colours")
def _colours(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    said = json.dumps(chart.read(given or {}))
    return Taken({name: said} if given else {}, {name: said})


@operation(writes=True, draws=True, anew=("file",))
def bring_drawing(
    call: Call,
    file: Annotated[str, "A scan, a phone photo, a PSD or a video clip: its full path, or only its name as the person says it. Then it is looked for where people keep pictures."],
    title: Annotated[str, "What to call the sheet, in the person's words. Empty takes the file's name."] = "",
    whole: Annotated[bool, "Keep the whole photo, with the table around the paper."] = False,
) -> Answer:
    """Put the person's own drawing on a new sheet. When it lies on paper, the paper is found, laid straight and taken away; the marks stay exactly as they were drawn, pencil as pencil. Any other picture comes as it is. The file itself is left alone."""
    from ..drawers import picture_file
    from ..moving import brought
    from . import files

    path, chosen = _file(call, file)
    if path.suffix.lower() in brought.SUFFIXES:
        try:
            sheet, clip = brought.lay_down(call, path, title)
        except brought.NotAClip:
            raise Trouble("not_a_clip", given=path.name) from None
        return Answer({"sheet": sheet, "version": clip.id, "size": f"{clip.width}x{clip.height}", "drawing": False, **chosen}, Next("look", {"sheet": sheet}, call.say("moving.next.brought")))
    try:
        came = files.picture(path)
    except (OSError, ValueError, SyntaxError):
        raise Trouble("not_a_picture", given=path.name) from None
    paper = sheets.new(call, title or path.stem)
    target = call.places.output / "underlight" / f"brought-{paper.id}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    if (came.marks[..., 3] < 0.98).any():
        files.write(target, came.marks, came)
    else:
        files.write(target, came.marks[..., :3], came)
    first = _laid_down(call, paper.id, target, came, ())
    drawn = None if whole or picture_file.read(path).texts.keys() & {"workflow", "prompt"} else files.drawing(target)  # what a program drew is no photo of paper
    told = {"sheet": paper.id, "version": first.id, "size": "%dx%d" % came.size, "drawing": drawn is not None, **chosen}
    if drawn is None:
        return Answer(told, Next("look", {"sheet": paper.id}, call.say("drawings.next.whole" if whole else "drawings.next.picture")))
    lifted = target.with_name(f"drawing-{paper.id}.png")
    files.keep(lifted, drawn)
    second = _laid_down(call, paper.id, lifted, drawn, (_piece(call, files.clear_beside(lifted)),), source=first.id)
    return Answer({**told, "version": second.id, "photo": first.id, "size": "%dx%d" % drawn.size}, Next("look", {"sheet": paper.id}, call.say("drawings.next.drawing")))


@operation(writes=True, draws=True)
def colour_areas(
    call: Call,
    colours: Annotated[dict[str, str], 'New colours, such as {"3": "#c23a2e", "#ffffff": "#f4e9d8"}. A number is one area; a colour stands for every area that has it now. Leave it out to get the areas with their numbers.'] = {},
    close: Annotated[list[list[list[float]]], "Where an outline is open and a thing shares its number with the paper: lines across the opening, as points [across, down] from 0 to 1, such as [[[0.46, 0.74], [0.75, 0.86]]]. You get the map with new numbers."] = [],  # noqa: B006
    idea: Annotated[str, "What the person said, short and in their language: they read it as the title."] = "",
    sheet: Annotated[str, "Which sheet. Empty takes the one last worked on."] = "",
    version: Annotated[str, "Which of its versions. Empty takes the one on top."] = "",
) -> Answer:
    """Colour the areas between the lines of a drawing, or change colours that are there, at once and without a model. Call it without colours first: you get a map with the number of each area. The lines stay as they are."""
    paper = sheets.read(call, sheet)
    under = paper.version(version) if version else on_top(paper)
    path = _found(call, paper, under)
    for line in close:
        _closed(path, line)
    if not colours:
        return _map(call, paper, under, path)
    from . import kept

    new = chart.read(colours)
    areas, shade = kept.read(path)
    try:
        areas = areas.changed(new)
    except KeyError as unknown:
        raise Trouble("unknown_area", Repair("colour_areas", {"sheet": paper.id, "version": under.id}), given=unknown.args[0], count=len(areas.colours) - 1) from None
    made = _keep(call, paper, under, path, areas, shade, new, idea)
    return Answer({"sheet": paper.id, "version": made.id}, Next("look", {"sheet": paper.id}, call.say("drawings.next.look")))


@operation(doors=("page",))
def open_colours(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."], close: Annotated[list[list[float]], "A line across the opening of an outline, as points from 0 to 1."] = []) -> Answer:  # noqa: B006
    """What the page needs to change colours under the hand: the areas, the lines, the shadows, and the colour of every area. `divided` says whether the line made two of one."""
    from . import kept

    paper = sheets.read(call, sheet)
    under = paper.version(version)
    path = _found(call, paper, under)
    divided = bool(close) and _closed(path, close)
    areas, shade = kept.read(path)
    folder = path.parent.relative_to(call.places.output.resolve()).as_posix()

    def address(what: str) -> str:
        file = kept.beside(path, what)
        return f"/api/view?{urlencode({'filename': file.name, 'subfolder': folder, 'type': 'output', 'at': file.stat().st_mtime_ns})}"

    return Answer({
        "version": under.id, "divided": divided, "areas": address(kept.AREAS), "lines": address(kept.LINES),
        "shade": address(kept.SHADE) if shade and under.settings.get("shadow") else "",
        "colours": ["#%02x%02x%02x" % tuple(colour) for colour in areas.colours[1:].tolist()],
    })


def _file(call: Call, file: str) -> tuple[Path, dict[str, str]]:
    """The page only names what was laid into the input folder. The person's own AI and the terminal can read the disk anyway."""
    from ..moving import brought

    if call.door != "page":
        return lying.find(call, file, "bring_drawing", "file", (*lying.PICTURES, ".psd", *brought.SUFFIXES))
    folder = call.places.input.resolve()
    path = (folder / file.strip().strip('"').removesuffix(" [input]")).resolve()
    if not path.is_file() or not path.is_relative_to(folder):
        raise Trouble("no_such_picture", Repair("bring_drawing"), given=file)
    return path, {}


def _piece(call: Call, path: Path) -> sheets.Piece:
    return sheets.Piece(path.relative_to(call.places.output).as_posix(), "other")


def _laid_down(call: Call, sheet: str, path: Path, drawn: Any, more: tuple[sheets.Piece, ...], source: str = "") -> sheets.Version:
    name = path.relative_to(call.places.output).as_posix()
    return sheets.add(call, sheet, card="", choice="", source=source, state="done", picture=name, pieces=(sheets.Piece(name), *more), width=drawn.size[0], height=drawn.size[1])


def _found(call: Call, paper: sheets.Sheet, version: sheets.Version) -> Path:
    """The picture of this version, with its areas beside it. They are looked for once."""
    from ..flats import find_areas
    from . import files, kept

    path = path_of(call, paper.id, version.id)
    if not kept.there(path):
        drawing = files.drawing(path)
        if drawing is None:
            raise Trouble("not_a_drawing", Repair("make", {"card": "picture_to_lines", "idea": version.idea or paper.title, "sheet": paper.id, "settings": {"picture": version.id}}))
        kept.write(path, find_areas(drawing.marks), None, drawing.marks)
    return path


def layers_file(call: Call, version: sheets.Version) -> Path | None:
    """The PSD of a coloured drawing, written now when it is not there yet. None for any other picture."""
    from . import files, kept
    from .laid import Laid

    path = call.places.output / version.picture
    if version.card != CARD or not kept.there(path) or not files.clear_beside(path).is_file():
        return None
    if path.with_suffix(".psd").is_file():
        return path.with_suffix(".psd")
    return Laid(files.drawing(path), *kept.read(path), bool(version.settings.get("shadow"))).save_layers(path)


def _closed(path: Path, line: list[list[float]]) -> bool:
    from . import kept

    fits = len(line) > 1 and all(len(point) == 2 and all(isinstance(side, (int, float)) and 0 <= side <= 1 for side in point) for point in line)
    if not fits:
        raise Trouble("wrong_line", Repair("colour_areas"), given=str(line)[:80])
    return kept.divide(path, line)


def _keep(call: Call, paper: sheets.Sheet, under: sheets.Version, path: Path, areas: Any, shade: Any, new: dict[str, str], idea: str) -> sheets.Version:
    from . import files, kept
    from .laid import Laid

    drawing = files.drawing(path)
    before = under.settings if under.card == CARD else {}
    laid = Laid(drawing, areas, shade, bool(before.get("shadow")))
    target = call.places.output / "underlight" / f"colours-{paper.id}-{time.time_ns():x}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    files.write(target, laid.picture(), drawing)
    if files.clear_beside(path).is_file():
        shutil.copyfile(files.clear_beside(path), files.clear_beside(target))
    else:
        files.write(files.clear_beside(target), drawing.marks, drawing)
    kept.write(target, areas, shade, drawing.marks)
    name = target.relative_to(call.places.output).as_posix()
    pieces = (sheets.Piece(name), _piece(call, files.clear_beside(target)))
    settings = {
        "drawing": before.get("drawing", under.id), "areas": f"{kept.beside(path, kept.AREAS).relative_to(call.places.output.resolve()).as_posix()} [output]",
        "colours": json.dumps(new), "shadow": laid.shaded, **{name: before[name] for name in ("like", "ground") if before.get(name)},
    }
    made = sheets.add(
        call, paper.id, card=CARD, choice="chart", idea=idea, settings=settings, touched=("colours",) if call.door == "page" else (),
        source=under.id, state="done", picture=name, pieces=pieces, width=drawing.size[0], height=drawing.size[1],
    )
    threading.Thread(target=_layers, args=(call, laid, target, paper.id, made.id, pieces), name="underlight layers", daemon=False).start()
    return made


def _layers(call: Call, laid: Any, target: Path, sheet: str, version: str, pieces: tuple[sheets.Piece, ...]) -> None:
    """The PSD of a large scan takes seconds, and nobody has to wait for it."""
    try:
        file = laid.save_layers(target)
        sheets.change(call, sheet, version, pieces=(*pieces, _piece(call, file)))
    except Exception:
        log.exception("the layers of %s %s could not be written", sheet, version)


def _map(call: Call, paper: sheets.Sheet, version: sheets.Version, path: Path) -> Answer:
    from PIL import Image

    from . import kept, numbered

    areas, _ = kept.read(path)
    file = kept.beside(path, ".map.png")
    with Image.open(kept.beside(path, kept.LINES)) as lines:
        numbered.drawn(areas, lines, _NUMBERED).save(file)
    name = file.relative_to(call.places.output.resolve()).as_posix()
    pieces = [piece for piece in version.pieces if piece.file != name] + [sheets.Piece(name, "picture", {"map": True})]
    sheets.change(call, paper.id, version.id, pieces=tuple(pieces))
    number = sum(piece.kind == "picture" for piece in pieces)
    return Answer(
        {
            "sheet": paper.id, "version": version.id, "areas": numbered.told(areas, _NUMBERED), "all_areas": len(areas.colours) - 1,
            "pictures": [{"path": f"/underlight/picture/{paper.id}/{version.id}?{urlencode({'for': 'ai', 'number': number})}"}],
        },
        Next("colour_areas", {"sheet": paper.id, "version": version.id, "colours": {"1": "#f4e9d8"}}, call.say("drawings.next.colour")),
    )


def _colours_of(path: Path) -> list[str]:
    from .palette import main_colours

    return main_colours(path)
