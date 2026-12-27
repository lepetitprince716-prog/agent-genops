"""Everything a repair changes goes through here, so that it can be put back."""
from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..hub import Call, Trouble, places


@dataclass
class Change:
    """`moved` holds pairs of old and new path in the order they were moved."""

    id: str
    at: str
    moved: list[list[str]] = field(default_factory=list)


class Hand:
    """Moves things for one repair and remembers where they were."""

    def __init__(self, id: str) -> None:
        self.change = Change(id, time.strftime("%Y-%m-%d %H:%M:%S"))

    def move(self, old: Path, new: Path) -> Path:
        new = _free(new)
        new.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(old, new)
        except PermissionError:
            raise Trouble("file_in_use", file=old.name) from None
        self.change.moved.append([str(old), str(new)])
        return new

    def off(self, path: Path, ending: str) -> Path:
        """Out of use, in the same folder: ComfyUI does not read names with this ending."""
        return self.move(path, path.with_name(path.name + ending))

    def rewrite(self, path: Path, text: str) -> None:
        self.off(path, ".before-repair")
        places.write(path, text)


@contextmanager
def changing(call: Call, id: str) -> Iterator[Hand]:
    hand = Hand(id)
    try:
        yield hand
    except BaseException:
        _back(hand.change)
        raise
    if hand.change.moved:
        _write(call, [*_read(call), hand.change])


def can_go_back(call: Call, id: str) -> bool:
    return any(change.id == id for change in _read(call))


def put_back(call: Call, id: str) -> list[str]:
    """Undo the last repair with this id. Returns what is back in its place."""
    known = _read(call)
    change = next((c for c in reversed(known) if c.id == id), None)
    if change is None:
        raise Trouble("nothing_to_put_back", given=id, known=", ".join(c.id for c in known[-5:]) or "-")
    back = _back(change)
    known.remove(change)
    _write(call, known)
    return back


def _back(change: Change) -> list[str]:
    back = []
    for old, new in reversed(change.moved):
        if not Path(new).exists():
            continue
        if Path(old).exists():
            os.rename(old, _free(Path(old + ".after-repair")))
        os.rename(new, old)
        back.append(old)
    return back


def _free(path: Path) -> Path:
    tried, number = path, 2
    while tried.exists():
        tried = path.with_name(f"{path.stem}-{number}{path.suffix}")
        number += 1
    return tried


def _file(call: Call) -> Path:
    return call.places.data / "repairs.json"


def _read(call: Call) -> list[Change]:
    try:
        return [Change(**c) for c in json.loads(_file(call).read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return []


def _write(call: Call, known: list[Change]) -> None:
    places.write(_file(call), json.dumps([asdict(c) for c in known], ensure_ascii=False, indent=1))
