from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..hub import Call
from . import memory, picture_file, search, store
from .files import PUT_AWAY, id_of, same
from .library import READERS, files_worn, library
from .memory import Memory

SHARED = "shared"
_AT_ONCE = 60
_LIST_AGAIN = 3
_SITTING = 90 * 60


@dataclass(frozen=True)
class Picture:
    """A picture in ComfyUI's output folder. `file` is its path in there."""

    id: str
    path: Path
    file: str
    made: float
    stamp: str
    memory: Memory | None = None
    width: int = 0
    height: int = 0


class Gallery:
    """The pictures of one ComfyUI, newest first. A page is read when it is shown; the rest is read behind it, so that searching finds them."""

    def __init__(self, output: Path, kept: store.Store) -> None:
        self._output, self._store = output, kept
        self._changed = threading.Condition()
        self._listed = (0.0, list[Picture]())
        self._by_id: dict[str, Picture] = {}
        self._told: tuple[Any, dict[str, Memory]] = (None, {})
        self._read_already = {path: stamp for path, stamp in kept.ask("select path, stamp from pictures")}
        self._reading = False
        self._closed = False
        self._reader: threading.Thread | None = None

    def newest(self, wanted: str = "", after: int = 0, count: int = 60, may_tell: Callable[[Picture], bool] | None = None, only: Callable[[Picture], bool] | None = None, last: Callable[[list[Picture]], list[Picture]] = list) -> tuple[list[Picture], int, int]:
        """A page of pictures, how many there are, and how many are still to be read before a search has seen them all.
        `may_tell`: whose words may answer the search. Of the others only the name of the file does, or each word could be guessed."""
        found = self._list()
        if wanted.strip():
            found = self._search(found, wanted)
            if may_tell:
                parts = search.words(wanted)
                found = [picture for picture in found if all(part in search.plain(picture.file.replace("_", " ")) for part in parts) or may_tell(self._with_memory(picture))]
        if only:
            found = [picture for picture in found if only(picture)]
        found = last(found)
        page = [self._with_memory(picture) for picture in found[after : after + count]]
        self._read_behind()
        return page, len(found), self._unread()

    def files(self) -> list[str]:
        return [picture.file for picture in self._list()]

    def find(self, wanted: str) -> Picture | None:
        """One picture by its id or its path in the output folder. A short name on Windows or a link is another path to the same file."""
        found = self._list()
        path = self._output / wanted
        picture = self._by_id.get(wanted) or self._by_id.get(id_of(path)) or _same_file(path, found)
        return self._with_memory(picture) if picture else None

    def last_with(self) -> dict[str, Picture]:
        """For each style and base model, the newest picture made with it that lies here."""
        there = {str(picture.path): picture for picture in self._list()}
        self._read_behind()
        last: dict[str, Picture] = {}
        for path, facts in self._store.ask("select path, facts from pictures order by made desc"):
            if picture := there.get(path):
                told = json.loads(facts).get("memory", {})
                for name in (told.get("base", ""), *(style["name"] for style in told.get("styles", ()))):
                    last.setdefault(same(name), picture)
        return last

    def memories(self) -> dict[str, Memory]:
        """What every picture that was read knows, by its path in the output folder."""
        there = {str(picture.path): picture for picture in self._list()}
        self._read_behind()
        state = (self._listed[0], len(self._read_already))
        if self._told[0] != state:
            rows = self._store.ask("select path, facts from pictures")
            self._told = (state, {there[path].file: memory.again(json.loads(facts).get("memory", {})) for path, facts in rows if path in there})
        return self._told[1]

    def look_again(self) -> None:
        self._listed = (0.0, self._listed[1])

    def _list(self) -> list[Picture]:
        at, found = self._listed
        if at and time.monotonic() - at < _LIST_AGAIN:
            return found
        found = sorted(_pictures(self._output), key=lambda picture: picture.made, reverse=True)
        self._listed = (time.monotonic(), found)
        self._by_id = {picture.id: picture for picture in found}
        return found

    def _unread(self) -> int:
        return sum(self._read_already.get(str(picture.path)) != picture.stamp for picture in self._listed[1])

    def _search(self, found: list[Picture], wanted: str) -> list[Picture]:
        parts = search.words(wanted)
        either = [[part, *(search.plain(file.replace("_", " ")) for file in files_worn(part))] for part in parts]
        like = "words like ? escape '~'"
        question = " and ".join(f"({' or '.join([like] * len(one))})" for one in either) or "1"
        given = [f"%{part.replace('~', '~~').replace('%', '~%').replace('_', '~_')}%" for one in either for part in one]
        answers = {path for path, in self._store.ask(f"select path from pictures where {question}", *given)}
        return [picture for picture in found if str(picture.path) in answers]

    def _with_memory(self, picture: Picture) -> Picture:
        path = str(picture.path)
        if self._read_already.get(path) != picture.stamp:
            self._read([picture])
        rows = self._store.ask("select facts from pictures where path = ?", path)
        told = json.loads(rows[0][0]) if rows else {}
        return Picture(picture.id, picture.path, picture.file, picture.made, picture.stamp, memory.again(told.get("memory", {})), told.get("width", 0), told.get("height", 0))

    def _read(self, pictures: list[Picture]) -> None:
        rows = []
        with ThreadPoolExecutor(READERS if len(pictures) > 1 else 1, "underlight drawer reader") as readers:
            all_written = list(readers.map(lambda picture: picture_file.read(picture.path), pictures))
        for picture, written in zip(pictures, all_written):
            known = memory.understand(written.texts)
            words = search.plain(" ".join([known.idea, known.words, known.base, known.written_by, *(style["name"] for style in known.styles), picture.file]).replace("_", " "))
            rows.append((str(picture.path), picture.stamp, picture.made, words, store.text({"width": written.width, "height": written.height, "memory": known.told()})))
        self._store.keep("pictures", rows)
        self._read_already.update({row[0]: row[1] for row in rows})

    def _read_behind(self) -> None:
        with self._changed:
            if self._reading or not self._unread():
                return
            self._reading = True
        self._reader = threading.Thread(target=self._read_rest, name="underlight drawer pictures", daemon=True)
        self._reader.start()

    def close(self) -> None:
        self._closed = True
        if self._reader:
            self._reader.join()

    def _read_rest(self) -> None:
        try:
            left = [picture for picture in self._listed[1] if self._read_already.get(str(picture.path)) != picture.stamp]
            for start in range(0, len(left), _AT_ONCE):
                if self._closed:
                    return
                self._read(left[start : start + _AT_ONCE])
                time.sleep(0.02)
            there = {str(picture.path) for picture in self._listed[1]}
            gone = [path for path in self._read_already if path not in there]
            self._store.forget("pictures", "path", gone)
            for path in gone:
                self._read_already.pop(path, None)
        finally:
            self._reading = False


def sittings(pictures: list[Picture]) -> list[int]:
    """At which places of a page a new sitting begins: pictures made without a longer pause belong together."""
    return [n for n, picture in enumerate(pictures) if n == 0 or pictures[n - 1].made - picture.made > _SITTING]


def _same_file(path: Path, pictures: list[Picture]) -> Picture | None:
    real = os.path.normcase(os.path.realpath(path))
    name = os.path.basename(real)
    return next((picture for picture in pictures if os.path.normcase(picture.path.name) == name and os.path.normcase(os.path.realpath(picture.path)) == real), None)


def _pictures(output: Path) -> list[Picture]:
    found, waiting = [], [str(output)]
    while waiting:
        try:
            entries = list(os.scandir(waiting.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if entry.name.lower() not in (PUT_AWAY, SHARED):
                        waiting.append(entry.path)
                elif entry.name.lower().endswith(picture_file.ENDINGS):
                    state = entry.stat()
                    found.append(Picture(id_of(entry.path), Path(entry.path), os.path.relpath(entry.path, output).replace("\\", "/"), state.st_mtime, f"{state.st_size}-{state.st_mtime_ns}"))
            except OSError:
                continue
    return found


_open: dict[Path, Gallery] = {}
_lock = threading.Lock()


def gallery(call: Call) -> Gallery:
    with _lock:
        if call.places.output not in _open:
            _open[call.places.output] = Gallery(call.places.output, library(call).store)
        return _open[call.places.output]


def close_all() -> None:
    while _open:
        _open.popitem()[1].close()
