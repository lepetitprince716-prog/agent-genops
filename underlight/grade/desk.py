from __future__ import annotations

import base64
import hashlib
import io
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from ..cards import Taken, holding, kind, loadable, on_top, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, clip_of, operation, path_of, saving, settings, sheets, turned
from . import numbers

if TYPE_CHECKING:
    import numpy as np

    from .cube import Cube
    from .work import Grade

CARD, LIKE = "grade", "like"
_FOLDER = "underlight"
_LARGEST_CUBE = 80_000_000
_SEEN = 400


@shelf.kind("colours")
class Grading(shelf.Card):
    """Nobody has to name a number: a picture nobody graded is brought to an even light, and `like` lends it the colours of another.
    The page has no words of the person for this, so what was set gives the version its name."""

    keeps_all = True

    def titled(self, call: Call, idea: str, settings: Mapping[str, Any]) -> str:
        return in_words(call, self, settings)

    def asked(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
        if paper is None or not paper.now:
            return given
        said = dict(given["settings"])
        version = _ungraded(paper, said.get("picture"))
        film = clip_of(call, version) is not None
        if film and said.get("place"):
            raise Trouble("clip_has_no_place", Repair("make", {"card": CARD, "sheet": paper.id, "settings": {**said, "place": ""}}))
        other = said.pop(LIKE, None)
        before = holding.before(paper, self)
        fresh = not before or not before.on_top
        if other:
            from . import match

            said = {**match.like(_small(call, paper.id, version.id), _other(call, paper, other)), **said}
        elif fresh and call.door != "page" and not {*said} & {"look", "cube", *numbers.NAMES}:
            from . import match

            said = {**match.tidied(_small(call, paper.id, version.id)), **said}
        choice = self.choice(given["model"] or ("clip" if film else "picture"))
        now = {**(before.settings if before and not fresh else {}), **self.spelled_out(said, choice)}
        return {**given, "settings": said, "model": given["model"] or ("clip" if film else ""), "idea": given["idea"] if given["idea"] and call.door != "page" else in_words(settings.to_person(call), self, now)}


def in_words(call: Call, card: shelf.Card, said: Mapping[str, Any]) -> str:
    """The look by its name, or the two things that were turned furthest."""
    known = numbers.read({name: said.get(name) for name in numbers.NAMES})
    look = next((option for control in card.controls if control.id == "look" for option, values in control.options.items() if numbers.read(values) == known), "")
    if look:
        return call.say(f"card.{card.id}.look.{look}")
    turned = {name: known[name] / numbers.LIMITS[name][1] for name in ("exposure", "contrast", "warmth", "tint", "saturation")}
    furthest = sorted((name for name, value in turned.items() if abs(value) >= 0.05), key=lambda name: -abs(turned[name]))[:2]
    return call.say("grade.and").join(call.say(f"grade.{name}.{'more' if turned[name] > 0 else 'less'}") for name in furthest) or call.say(f"card.{card.id}.name")


def _ungraded(paper: sheets.Sheet, given: Any) -> sheets.Version:
    """The version before anything was graded. What is set once more starts from it, so colour never piles up."""
    version = paper.version(str(given)) if given else on_top(paper)
    while version.card == CARD and version.source:
        version = paper.version(version.source)
    return version


@kind("ungraded")
def _picture(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    version = _ungraded(paper, given)
    clip = clip_of(call, version)
    file = f"{clip.relative_to(call.places.output.resolve()).as_posix()} [output]" if clip else loadable(call, paper.id, version.id)
    return Taken({name: version.id}, {name: file}, version.id, (version.width, version.height), choice="clip" if clip else "picture")


@kind("place_if_any", as_given=True)
def _place(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    from ..circle import marks

    if not given:
        return Taken()
    marks.file(call, str(given))
    return Taken({name: given}, {name: given})


@kind("cube_if_any", as_given=True)
def _cube(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The name of a table that was brought already, or for an AI the path of a file on this computer."""
    if given and not str(given).startswith(f"{_FOLDER}/"):
        given = _brought(call, _outside(call, str(given)))
    if given:
        _table(call, given)
    return Taken({name: given or ""}, {name: given or ""})


@operation(doors=("page",))
def take_colours(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version. Empty takes the one on top."] = "") -> Answer:
    """What the page needs to grade a picture: the picture before anything was graded, the numbers it was graded with, and those that bring it to an even light."""
    from . import match

    paper = sheets.read(call, sheet)
    shown = paper.version(version) if version else on_top(paper)
    first = _ungraded(paper, shown.id)
    was = {**shown.settings, **turned.values(shown.turned)} if shown.card == CARD else {}
    return Answer({
        "version": first.id, "graded": shown.card == CARD, "said": {name: was.get(name, 0) for name in numbers.NAMES}, **turned.reason(shown.turned), "tidy": match.tidied(_small(call, paper.id, first.id)),
        "place": was.get("place", ""), "only_there": bool(was.get("only_there")), "cube": was.get("cube", ""), "cube_amount": was.get("cube_amount", 1),
    })


@operation(doors=("page",))
def colours_like(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "Which version."],
    other: Annotated[dict[str, Any], "The picture that lends its colours: {\"sheet\": id, \"version\": id}, or {\"file\": name in the input folder}."],
) -> Answer:
    """The numbers that bring one picture to the colours of another."""
    from . import match

    paper = sheets.read(call, sheet)
    return Answer({"said": match.like(_small(call, paper.id, version), _other(call, paper, other))})


@operation(doors=("page",))
def share_of_place(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "Which version."],
    place: Annotated[str, "The mark, as `mark_drawn` named it."],
    only_there: Annotated[bool, "Only the marked place changes. Else only it stays."] = False,
) -> Answer:
    """How much of the new colours every spot takes, as a grey picture."""
    import numpy as np
    from PIL import Image

    from ..circle import marks
    from . import place as places

    with Image.open(path_of(call, sheet, version)) as opened:
        opened.draft("RGB", (places.LARGEST, places.LARGEST))
        picture = np.asarray(opened.convert("RGB"), np.float32) / 255
    shares = places.share(marks.read(call, place), picture, only_there)
    return Answer({"share": _address(Image.fromarray(np.rint(shares * 255).astype(np.uint8)))})


@operation(doors=("page",), writes=True)
def bring_cube(call: Call, name: Annotated[str, "The file's name."], text: Annotated[str, "What is in it."]) -> Answer:
    """Take in a .cube, the table of colours other programs write."""
    if len(text) > _LARGEST_CUBE:
        raise Trouble("not_a_cube", given=name)
    return Answer(_shown(call, _brought(call, (name, text))))


@operation(doors=("page",))
def show_cube(call: Call, cube: Annotated[str, "The name `bring_cube` gave."]) -> Answer:
    """A table that was brought, for the graphics card."""
    return Answer(_shown(call, cube))


@operation(writes=True)
def save_cube(
    call: Call,
    sheet: Annotated[str, "Empty: the last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
    said: Annotated[dict[str, Any], "Numbers that are not on a version yet, by the names of the card `grade`."] = {},  # noqa: B006
    folder: Annotated[str, "Only when the person names one: its full path. Otherwise where their pictures are saved."] = "",
) -> Answer:
    """Save the colours that were set as a .cube, which video editors and cameras load. A circled place cannot go into it."""
    from . import cube as cubes

    paper = sheets.read(call, sheet)
    wanted = paper.version(version)
    its = said or (wanted.settings if wanted.card == CARD else {})
    grade = grade_of(call, its)
    if grade.rests:
        raise Trouble("nothing_graded", Repair("make", {"card": CARD, "sheet": paper.id}))
    chosen = folder or settings.read(call).get("saving", {}).get("folder", "")
    target = Path(chosen).expanduser() if chosen else saving.pictures_folder()
    if not target.is_absolute():
        raise Trouble("folder_unclear", given=folder)
    name = in_words(call, shelf.card(CARD), its)
    try:
        target.mkdir(parents=not chosen, exist_ok=True)
        saved = saving.write_new(target, saving.name_from(f"{paper.title} {name}"), ".cube", cubes.written(cubes.of(grade.of), name.encode("ascii", "ignore").decode().strip(" ,") or "Underlight").encode())
    except OSError as error:
        raise Trouble("cannot_save", Repair("save_cube", {"sheet": paper.id, "version": wanted.id, "said": said, "folder": str(call.places.output / "saved")}), folder=str(target), detail=error.strerror or type(error).__name__) from None
    from ..export import can_be_shown

    can_be_shown(saved)
    return Answer({"file": str(saved)}, Next("open_desk", {"sheet": paper.id}, call.say("hub.next.show_person")) if call.door == "chat" else None)


def grade_of(call: Call, said: Mapping[str, Any]) -> Grade:
    from .work import Grade

    return Grade(numbers.read(said), _table(call, str(said["cube"])) if said.get("cube") else None, float(said.get("cube_amount", 1)))


def _small(call: Call, sheet: str, version: str) -> np.ndarray:
    return _thumbnail(path_of(call, sheet, version))


def _thumbnail(path: Path) -> np.ndarray:
    import numpy as np
    from PIL import Image

    with Image.open(path) as opened:
        opened.draft("RGB", (_SEEN, _SEEN))
        opened.thumbnail((_SEEN, _SEEN))
        colours = np.asarray(opened.convert("RGBA"), np.float32) / 255
    solid = colours[..., 3] > 0.5
    return colours[solid][..., :3] if solid.any() else colours[..., :3]


def _other(call: Call, paper: sheets.Sheet, given: Any) -> np.ndarray:
    """The picture that lends its colours: a file, another sheet, or a version of this one."""
    said = given if isinstance(given, dict) else {"file": str(given)}
    if said.get("file"):
        path = _outside(call, str(said["file"]))
    else:
        its = sheets.read(call, str(said["sheet"])) if said.get("sheet") else paper
        path = path_of(call, its.id, its.version(str(said.get("version") or "")).id)
    try:
        return _thumbnail(path)
    except (OSError, ValueError, SyntaxError):
        raise Trouble("not_a_picture", given=path.name) from None


def _outside(call: Call, file: str) -> Path:
    """The page only names what lies in the input folder. An AI on this computer can read the disk anyway."""
    folder = call.places.input.resolve()
    path = (folder / file.strip().strip('"').removesuffix(" [input]")).resolve()
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("no_such_file", Repair("list_cards", {"card": CARD}), given=file)
    return path


def _brought(call: Call, given: Path | tuple[str, str]) -> str:
    """Kept under what is in it, so that a sheet of last month still finds its table."""
    name, text = (given.name, given.read_text(encoding="utf-8", errors="replace")) if isinstance(given, Path) else given
    _read(text, name)
    kept = f"{_FOLDER}/{hashlib.sha256(text.encode()).hexdigest()[:8]}-{saving.name_from(Path(name).stem)}.cube"
    target = call.places.input / kept
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    return kept


def _read(text: str, name: str) -> Cube:
    from . import cube

    try:
        return cube.read(text)
    except cube.NotACube:
        raise Trouble("not_a_cube", given=name) from None


def _table(call: Call, name: str) -> Cube:
    path = (call.places.input / name).resolve()
    if not path.is_relative_to(call.places.input.resolve()) or not path.is_file():
        raise Trouble("no_such_file", Repair("list_cards", {"card": CARD}), given=name)
    return _read(path.read_text(encoding="utf-8", errors="replace"), path.name)


def _shown(call: Call, name: str) -> dict[str, Any]:
    table = _table(call, name)
    return {"cube": name, "name": Path(name).stem.partition("-")[2], "size": len(table.table), "low": table.low, "high": table.high, "values": base64.b64encode(table.halves()).decode()}


def _address(image: Any) -> str:
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=2)
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
