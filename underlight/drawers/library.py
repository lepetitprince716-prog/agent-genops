from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..hub import Call
from ..hub.texts import worded
from ..models import called
from . import facts as reading
from . import files, ours, own, search, store
from .blocks import Blocks
from .facts import Facts
from .families import Family, families, nearest
from .files import File, Kind, same
from .fit import Fit, measure, measure_kind

_AT_ONCE = 40
_LIST_AGAIN = 3
# Windows checks a file when it is opened for the first time. That is waiting, not work, and most of the time a first look takes.
READERS = 8


@dataclass(frozen=True)
class Thing:
    """A file with what is known about it. `read` is False until its first bytes have been opened.
    `words_for`: a style without a file, only words for this kind of base model."""

    file: File
    facts: Facts = Facts()
    sizes: str = ""
    read: bool = False
    fields: tuple[tuple[int, str], ...] = field(default=(), repr=False)
    words_for: str = ""
    called: str = ""
    """What the person calls it, or else our list."""

    @property
    def title(self) -> str:
        """What its maker calls it. Some write the word that calls a style there, which is no name."""
        if self.called:
            return self.called
        title = self.facts.title
        return title if title and not title.startswith("@") and title not in self.facts.triggers else Path(self.file.name).stem.replace("_", " ")


class Library:
    """The model files of one ComfyUI. Listing them takes a blink; their headers are read beside that, once, in the order they lie on the disk."""

    def __init__(self, folder: Path) -> None:
        self.store = store.Store(folder)
        self._changed = threading.Condition()
        self._listed: dict[Kind, tuple[float, list[File]]] = {}
        self._known: dict[str, tuple[str, Thing]] = {}
        self._reading: set[Kind] = set()
        self._blocks: dict[str, Blocks] = {}
        self._sizes: dict[frozenset, str] = {}
        self._fits: dict[tuple[str, str], Fit] = {}
        self._used: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        self._blocks = {id: {name: (out, into) for name, (out, into) in json.loads(blocks).items()} for id, blocks in self.store.ask("select id, blocks from sizes")}
        self._stored = {path: (stamp, sizes, facts) for path, stamp, sizes, facts in self.store.ask("select path, stamp, sizes, facts from files")}
        self._used = dict(self.store.ask("select name, at from used"))

    def look(self, call: Call, kind: Kind, patience: float = 0.25) -> tuple[list[Thing], int]:
        """Everything of a kind, and how many files are still to be read."""
        found = self._list(call, kind)
        unread = [file for file in found if (seen := self._recall(file)) is None or seen[0] != file.stamp]
        with self._changed:
            if unread and kind not in self._reading:
                self._reading.add(kind)
                threading.Thread(target=self._read, args=(kind, unread), name=f"underlight drawer {kind}", daemon=True).start()
            if unread:
                self._changed.wait_for(lambda: kind not in self._reading, patience)
        things = [seen[1] if (seen := self._known.get(file.id)) and seen[0] == file.stamp else _nameless(file) for file in found]
        said = own.kept(call)
        listed = {thing.file.id: worded(call.language, called(id)) for thing in things if kind == "style" and (id := ours.id_of(thing.file))}
        its = {thing.file.id: {**({"name": listed[thing.file.id]} if thing.file.id in listed else {}), **said.get(same(thing.file.name), {})} for thing in things}
        return [own.worn_by(thing, its[thing.file.id]) if its[thing.file.id] else thing for thing in things], sum(not thing.read for thing in things)

    def find(self, call: Call, kind: Kind, wanted: str) -> Thing | None:
        """One file by its id, or by the name ComfyUI's loader has for it."""
        things, _ = self.look(call, kind, 5)
        if kind == "style":
            from .word_styles import word_styles

            things = [*things, *word_styles(call)]
        exactly = next((thing for thing in things if thing.file.id == wanted or same(thing.file.name) == same(wanted)), None)
        return exactly or next((thing for thing in things if _loosely(wanted) and _loosely(wanted) in (_loosely(re.split(r"[\\/]", thing.file.name)[-1]), _loosely(thing.title))), None)

    def blocks(self, thing: Thing) -> Blocks:
        return self._blocks.get(thing.sizes, {})

    def family(self, thing: Thing) -> Family | None:
        return families()[thing.words_for] if thing.words_for else nearest(self.blocks(thing))

    def fit(self, style: Thing, base: Thing | Family | None) -> Fit:
        if base is None or not style.read:
            return Fit("unsure")
        if style.words_for:
            made_for, known = self.family(style), base if isinstance(base, Family) else self.family(base)
            return Fit("unsure" if known is None else "fits" if known is made_for else "other", made_for.name)
        if isinstance(base, Thing) and not base.sizes:
            return Fit("unsure")
        key = (style.sizes, base.id if isinstance(base, Family) else base.sizes)
        if key not in self._fits:
            blocks = self.blocks(style)
            self._fits[key] = measure_kind(blocks, base) if isinstance(base, Family) else measure(blocks, self.blocks(base))
        return self._fits[key]

    def used(self, name: str) -> float:
        return self._used.get(same(name), 0)

    def note_used(self, names: Iterable[str]) -> None:
        now = time.time()
        fresh = {same(name): now for name in names}
        self._used.update(fresh)
        self.store.keep("used", fresh.items())

    def change(self, thing: Thing, **known: object) -> Thing:
        """Add to what is known about a file, for example what its page says."""
        changed = dressed(replace(thing, facts=replace(thing.facts, **known)))
        self._keep([changed])
        return changed

    def look_again(self) -> None:
        self._listed.clear()

    def _list(self, call: Call, kind: Kind) -> list[File]:
        at, found = self._listed.get(kind, (0.0, []))
        if time.monotonic() - at > _LIST_AGAIN or not at:
            found = files.listed(call, kind)
            self._listed[kind] = (time.monotonic(), found)
        return found

    def _recall(self, file: File) -> tuple[str, Thing] | None:
        if file.id not in self._known and (kept := self._stored.pop(str(file.path), None)):
            stamp, sizes, told = kept
            self._known[file.id] = (stamp, dressed(Thing(file, ours.told(file, reading.again(json.loads(told))), sizes, True)))
        return self._known.get(file.id)

    def _read(self, kind: Kind, unread: list[File]) -> None:
        try:
            unread.sort(key=lambda file: str(file.path).lower())
            with ThreadPoolExecutor(READERS, "underlight drawer reader") as readers:
                for start in range(0, len(unread), _AT_ONCE):
                    some = unread[start : start + _AT_ONCE]
                    self._keep([self._opened(file, *read) for file, read in zip(some, readers.map(reading.read, some))])
        finally:
            with self._changed:
                self._reading.discard(kind)
                self._changed.notify_all()

    def _opened(self, file: File, told: Facts, blocks: Blocks) -> Thing:
        same = frozenset(blocks.items())
        sizes = self._sizes.get(same, "")
        if blocks and not sizes:
            written = store.text(dict(sorted(blocks.items())))
            sizes = self._sizes[same] = hashlib.sha1(written.encode()).hexdigest()[:16]
            self._blocks[sizes] = blocks
            self.store.keep("sizes", [(sizes, written)])
        return dressed(Thing(file, ours.told(file, told), sizes, True))

    def _keep(self, things: Iterable[Thing]) -> None:
        things = list(things)
        self.store.keep("files", [(str(thing.file.path), thing.file.kind, thing.file.stamp, thing.sizes, store.text(thing.facts.told())) for thing in things])
        self._known.update({thing.file.id: (thing.file.stamp, thing) for thing in things})


_open: dict[Path, Library] = {}
_lock = threading.Lock()


def library(call: Call) -> Library:
    folder = call.places.data / "drawers"
    with _lock:
        if folder not in _open:
            _open[folder] = Library(folder)
        return _open[folder]


def close_all() -> None:
    with _lock:
        for one in _open.values():
            one.store.close()
        _open.clear()


def _loosely(name: str) -> str:
    """A name as somebody remembers it: a sheet shows it without its ending, a title has spaces where the file has none."""
    return re.sub(r"[\s_\-]+", "", search.plain(name).removesuffix(".safetensors"))


def _nameless(file: File) -> Thing:
    return dressed(Thing(file, ours.told(file, Facts())))


def dressed(thing: Thing) -> Thing:
    told, name = thing.facts, Path(thing.file.name)
    fields = (
        (3, f"{thing.called} {told.title} {name.stem}"), (3, " ".join(told.triggers)), (2, " ".join(told.words)), (1, f"{told.made_for} {told.maker}"), (1, " ".join(name.parts[:-1])),
    )
    return replace(thing, fields=tuple((weight, search.plain(text.replace("_", " "))) for weight, text in fields if text.strip()))
