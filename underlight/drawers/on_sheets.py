from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from ..cards import trying
from ..hub import Call, sheets
from . import memory
from .gallery import Picture
from .memory import Memory

_seen: dict[Path, tuple[int, dict[str, Memory]]] = {}


def with_sheet(call: Call, picture: Picture) -> Picture:
    """A picture that lies on a sheet of the desk is told as the sheet tells it. That covers files that cannot carry words, such as clips."""
    known = known_files(call).get(picture.file)
    if known is None:
        return picture
    inside = picture.memory or Memory()
    return replace(picture, memory=replace(known, base=known.base or inside.base, styles=known.styles or inside.styles, negative=known.negative or inside.negative))


_grown: dict[Path, tuple[int, dict[str, str]]] = {}
_STEP = re.compile(r"(?:^|/)(\w+)-(v\d+)_\d+_\.\w+$")


def outgrown(call: Call, files: Iterable[str]) -> frozenset[str]:
    """Those of the files that lie there larger too, as the same picture, and those that only were a step on the way to one."""
    there, last = {*files}, _larger(call)

    def grew(file: str) -> bool:
        return (larger := last.get(file, "")) in there or bool(larger) and grew(larger)

    known, done = known_files(call), {f"{memory.sheet}-{memory.version}" for file, memory in known_files(call).items() if file in there}
    steps = (file for file in there if file not in known and (step := _STEP.search(file)) and f"{step[1]}-{step[2]}" in done)
    return frozenset([*(file for file in there if grew(file)), *steps])


def _larger(call: Call) -> dict[str, str]:
    """For each picture the file in which it was only made larger."""
    folder = call.places.data / "sheets"
    try:
        at = folder.stat().st_mtime_ns
    except OSError:
        return {}
    if _grown.get(folder, (0,))[0] != at:
        found = {}
        for paper in sheets.recent(call, 2000):
            by_id = {version.id: version for version in paper.versions}
            for its in paper.versions:
                source = by_id.get(its.source)
                if source is None or its.state != "done" or len(its.pieces) != 1 or len(source.pieces) != 1:
                    continue
                alike = its.card == source.card and its.prompt == source.prompt and its.settings.get("seed") == source.settings.get("seed")
                same = its.card == "enlarge" or alike and ((its.width or 0) > (source.width or 0) > 0 or its.width == source.width and its.settings == source.settings and its.choice == source.choice)
                if same and its.pieces[0].file and source.pieces[0].file:
                    found[source.pieces[0].file] = its.pieces[0].file
        _grown[folder] = (at, found)
    return _grown[folder][1]


def known_files(call: Call) -> dict[str, Memory]:
    folder = call.places.data / "sheets"
    try:
        # Every change of a sheet is a file moved into place, and that changes the folder's time.
        at = folder.stat().st_mtime_ns
    except OSError:
        return {}
    if _seen.get(folder, (0,))[0] != at:
        found = {}
        for paper in sheets.recent(call, 2000):
            for version in paper.versions:
                for piece in version.pieces or (sheets.Piece(version.picture),):
                    its = replace(version, settings=trying.with_facts(version.settings, piece.facts))
                    found.update({piece.file: memory.of_block(memory.block(paper.id, its))} if piece.file else {})
        _seen[folder] = (at, found)
    return _seen[folder][1]
