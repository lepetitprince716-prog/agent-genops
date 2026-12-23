"""A clip that was filmed or made elsewhere, laid on a sheet of its own."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..hub import Call, sheets
from . import film

SUFFIXES = (".mp4", ".mov", ".m4v", ".webm", ".mkv")


class NotAClip(ValueError):
    pass


def lay_down(call: Call, path: Path, title: str) -> tuple[str, sheets.Version]:
    """The file is copied as it is. A picture from its middle stands for it wherever it lies still."""
    import av

    try:
        its = film.facts(path)
        cover = film.upright(path, its.frames // 2)
    except (av.FFmpegError, OSError, IndexError, ValueError) as error:
        raise NotAClip(path.name) from error
    paper = sheets.new(call, title or path.stem)
    folder = call.places.output / "underlight"
    folder.mkdir(parents=True, exist_ok=True)
    clip, still = folder / f"brought-{paper.id}{path.suffix.lower()}", folder / f"brought-{paper.id}.png"
    shutil.copyfile(path, clip)
    cover.save(still, compress_level=4)
    name, film_name = (one.relative_to(call.places.output).as_posix() for one in (still, clip))
    pieces = (sheets.Piece(name), sheets.Piece(film_name, "clip", facts={"frames": its.frames, "rate": its.rate}))
    return paper.id, sheets.add(call, paper.id, card="", choice="", state="done", picture=name, pieces=pieces, width=cover.width, height=cover.height)
