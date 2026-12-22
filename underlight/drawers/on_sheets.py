from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ..hub import Call, sheets
from . import memory
from .gallery import Picture
from .memory import Memory

_seen: dict[Path, tuple[int, dict[str, Memory]]] = {}


def with_sheet(call: Call, picture: Picture) -> Picture:
    """A picture that lies on a sheet of the desk is told as the sheet tells it. That covers files that cannot carry words, such as clips."""
    known = _known(call).get(picture.file)
    if known is None:
        return picture
    inside = picture.memory or Memory()
    return replace(picture, memory=replace(known, base=known.base or inside.base, styles=known.styles or inside.styles, negative=known.negative or inside.negative))


def _known(call: Call) -> dict[str, Memory]:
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
                told = memory.of_block(memory.block(paper.id, version))
                found.update({file: told for file in {version.picture, *(piece.file for piece in version.pieces)} if file})
        _seen[folder] = (at, found)
    return _seen[folder][1]
