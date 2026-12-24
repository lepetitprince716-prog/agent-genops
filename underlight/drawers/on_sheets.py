from __future__ import annotations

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
