"""Everything that was ever drawn, newest first and across all sheets: one group for each press, dealt out in portions."""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Trouble, operation, places, sheets, texts

AT_ONCE = 60
GOING = ("waiting", "drawing")
_read: dict[Path, tuple[tuple[int, int], sheets.Sheet]] = {}


@operation(doors=("page",))
def list_drawn(
    call: Call,
    before: Annotated[str, "Go on below this one: the `below` of the answer before. Empty begins with the newest."] = "",
    count: Annotated[int, "How many groups, up to 60."] = 12,
    liked: Annotated[bool, "Only groups with a picture the person gave a heart."] = False,
) -> Answer:
    """What was drawn, newest first and across all sheets, one group for each press."""
    hearts, found, below = _hearts(call), [], ""
    wanted = min(max(count, 1), AT_ONCE)
    for place, paper, version in _all(call):
        its = hearts.get(f"{paper.id}/{version.id}", [])
        if before and place >= before or liked and not its:
            continue
        if version.state not in GOING and not any(piece.file and sheets.lies(call, piece.file) for piece in version.pieces):
            continue
        if len(found) == wanted:
            return Answer({"groups": found, "below": below})
        found.append(_told(call, paper, version, its))
        below = place
    return Answer({"groups": found, "below": ""})


@operation(doors=("page",))
def like(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "Which version."],
    number: Annotated[int, "Which of its pictures, from 1."] = 1,
    on: Annotated[bool, "False takes the heart away again."] = True,
) -> Answer:
    """Give one picture a heart, or take it back."""
    its = sheets.read(call, sheet).version(version)
    if not 1 <= number <= max(len(its.pieces), 1):
        raise Trouble("not_a_choice", argument="number", given=number, choices=f"1-{max(len(its.pieces), 1)}")
    hearts, name = _hearts(call), f"{sheet}/{its.id}"
    now = sorted({*hearts.get(name, []), number} if on else {*hearts.get(name, [])} - {number})
    places.write(_file(call), json.dumps({**{one: numbers for one, numbers in hearts.items() if one != name}, **({name: now} if now else {})}, indent=1))
    return Answer({"sheet": sheet, "version": its.id, "liked": now})


@operation(doors=("page",))
def list_hearts(call: Call) -> Answer:
    """The files of all pictures with a heart, by their paths in the output folder."""
    files, papers = [], {paper.id: paper for paper in _papers(call)}
    for name, numbers in _hearts(call).items():
        sheet, _, id = name.partition("/")
        version = next((one for one in papers[sheet].versions if one.id == id), None) if sheet in papers else None
        files += [version.pieces[number - 1].file for number in numbers if number <= len(version.pieces)] if version else []
    return Answer({"files": [file for file in files if file]})


def _all(call: Call) -> Iterator[tuple[str, sheets.Sheet, sheets.Version]]:
    """With a place that sorts by time. Two of one second stand in the order they were begun in."""
    lying = [(f"{version.made_at} {paper.id} {_number(version):06d}", paper, version) for paper in _papers(call) for version in paper.versions if _is_drawn(version) and not _is_picked(paper, version)]
    yield from sorted(lying, key=lambda one: one[0], reverse=True)


def _papers(call: Call) -> Iterator[sheets.Sheet]:
    """Every sheet. One that did not change since is not read again."""
    lying = {path: (stat.st_mtime_ns, stat.st_size) for path in (call.places.data / "sheets").glob("*.json") if (stat := _stat(path))}
    for path, state in lying.items():
        known = _read.get(path)
        if not known or known[0] != state:
            try:
                known = _read[path] = state, sheets.read(call, path.stem)
            except Trouble:
                continue
        yield known[1]


def _stat(path: Path) -> Any:
    try:
        return path.stat()
    except OSError:
        return None


def _number(version: sheets.Version) -> int:
    return int(re.sub(r"\D", "", version.id) or 0)


def _is_drawn(version: sheets.Version) -> bool:
    """Made by a card, or being made. A picture the person brought was not drawn, and neither was a try without anything to show."""
    return bool(version.card) and (version.state in GOING or any(piece.file for piece in version.pieces))


def _is_picked(paper: sheets.Sheet, version: sheets.Version) -> bool:
    """One of several, laid on top to go on with. It lies in its group already."""
    source = next((its for its in paper.versions if its.id == version.source), None)
    return bool(source and version.pieces) and {piece.file for piece in version.pieces} <= {piece.file for piece in source.pieces}


def _changed(call: Call, paper: sheets.Sheet, version: sheets.Version) -> sheets.Version | None:
    """The picture this one will be a change of, as long as there is nothing else to show. What has a size of its own is a new picture."""
    if version.state not in GOING or version.width or version.settings.get("width"):
        return None
    return next((its for its in paper.versions if its.id == version.source and its.picture and sheets.lies(call, its.picture)), None)


def _told(call: Call, paper: sheets.Sheet, version: sheets.Version, liked: list[int]) -> dict[str, Any]:
    before = _changed(call, paper, version)
    size = {"width": (before or version).width, "height": (before or version).height}
    pieces = [{**asdict(piece), **({"away": True} if piece.file and not sheets.lies(call, piece.file) else {}), "facts": {name: texts.worded(call.language, fact) for name, fact in piece.facts.items()}, "width": piece.facts.get("width") or size["width"], "height": piece.facts.get("height") or size["height"]} for piece in version.pieces]
    return {
        "sheet": paper.id, "version": version.id, "title": paper.title,
        **{name: getattr(version, name) for name in ("card", "choice", "idea", "prompt", "written_by", "state", "picture", "seconds", "made_at", "settings", "batch")}, **size,
        **({"changes": {"version": before.id, "file": before.picture}} if before else {}),
        "by_hand": {name: version.settings[name] for name in version.touched if name in version.settings},
        "pieces": pieces, "liked": liked,
    }


def _hearts(call: Call) -> dict[str, list[int]]:
    try:
        return dict(places.read(_file(call)))
    except (OSError, ValueError, TypeError):
        return {}


def _file(call: Call) -> Path:
    return call.places.data / "hearts.json"
