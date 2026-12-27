from __future__ import annotations

import hashlib
import io
import time
from pathlib import Path
from typing import BinaryIO

from ..hub import Call, Trouble, upright
from . import facts, ours
from .files import same
from .gallery import Picture, gallery
from .library import Thing, library

COVERS = Path(__file__).parent / "covers"
WIDTHS = (240, 480, 960, 1920)
_LARGEST = 120_000_000
_KEPT = 4000


def of(call: Call, id: str, width: int) -> bytes:
    """A reduced picture of a thing: its own, or for a style and a base model without one the last picture made with it."""
    width = next((known for known in WIDTHS if known >= width), WIDTHS[-1])
    source = _source(call, id)
    if source is None:
        raise Trouble("no_picture_yet")
    mark = source if isinstance(source, bytes) else f"{source}:{_state(source)}".encode()
    key = hashlib.sha256(mark + str(width).encode()).hexdigest()
    store = library(call).store
    if rows := store.ask("select picture from faces where key = ?", key):
        return rows[0][0]
    small = reduced(io.BytesIO(source) if isinstance(source, bytes) else source, width)
    if isinstance(source, Path) and f"{source}:{_state(source)}".encode() != mark:
        raise Trouble("no_picture_yet")
    store.keep("faces", [(key, time.time(), small)])
    _make_room(call)
    return small


def there(thing: Thing, last: dict[str, Picture]) -> str:
    """A mark of the picture that stands for a thing: another picture has another one. Empty without any."""
    if cover := _cover(thing):
        return _marked(cover)
    if picture := last.get(same(thing.file.name)):
        return picture.stamp[-12:]
    return thing.file.stamp[-12:] if thing.file.face or thing.facts.has_picture else ""


def its_own(thing: Thing, last: dict[str, Picture]) -> bool:
    """A picture of the person's or its maker's. Ours puts no file before another."""
    return bool(thing.file.face or thing.facts.has_picture or last.get(same(thing.file.name)))


def covers() -> list[str]:
    """What of our list has a picture of ours, also what is not on this computer yet."""
    return sorted(path.stem for path in COVERS.glob("*.webp"))


def reduced(source: Path | BinaryIO, width: int) -> bytes:
    from PIL import Image

    try:
        with Image.open(source) as opened:
            if opened.width * opened.height > _LARGEST:
                raise Trouble("no_picture_yet")
            opened.draft("RGB", (width, width * 4))
            image = upright(opened).convert("RGB")
            image.thumbnail((width, width * 4), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            image.save(out, "WEBP", quality=84, method=2)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise Trouble("no_picture_yet") from None
    return out.getvalue()


def _source(call: Call, id: str) -> Path | bytes | None:
    if picture := gallery(call).find(id):
        return picture.path
    lib = library(call)
    for kind in ("style", "base"):
        if thing := lib.find(call, kind, id):
            if cover := _cover(thing):
                return cover
            if last := gallery(call).last_with().get(same(thing.file.name)):
                return last.path
            return thing.file.face or (facts.picture_inside(thing.file) if thing.facts.has_picture else None)
    return COVERS / f"{id}.webp" if id in covers() else None


def _cover(thing: Thing) -> Path | None:
    """The same scene as each of our models and LoRAs draws it, by its id in the model list."""
    id = thing.words_for and thing.file.id or ours.id_of(thing.file)
    path = COVERS / f"{id}.webp"
    return path if id and path.is_file() else None


def _marked(path: Path) -> str:
    return hashlib.sha256(_state(path).encode()).hexdigest()[:12]


def _state(path: Path) -> str:
    try:
        state = path.stat()
    except OSError:
        return "gone"
    return f"{state.st_size}-{state.st_mtime_ns}"


def _make_room(call: Call) -> None:
    store = library(call).store
    if store.ask("select count(*) from faces")[0][0] > _KEPT + 500:
        store.forget("faces", "key", [key for key, in store.ask("select key from faces order by at limit 500")])
