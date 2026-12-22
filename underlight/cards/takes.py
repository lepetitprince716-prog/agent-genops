from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..hub import Call, sheets
from ..hub.pictures import path_of


@dataclass(frozen=True)
class Taken:
    """What a card works on beside words. `kept` goes into the sheet, `values` into the graph by the names its recipe binds, `source` is the version it all came from."""

    kept: dict[str, Any] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)
    source: str = ""


Kind = Callable[[Call, sheets.Sheet, str, Any], Taken]
_kinds: dict[str, Kind] = {}


def kind(name: str) -> Callable[[Kind], Kind]:
    """Teach the cards to take something new. The function gets the call, the sheet, the name the card uses for it, and what was given, None when nothing was."""

    def register(function: Kind) -> Kind:
        _kinds[name] = function
        return function

    return register


def needs_sheet(takes: dict[str, str]) -> bool:
    return any(what in _kinds for what in takes.values())


def take(call: Call, takes: dict[str, str], paper: sheets.Sheet | None, given: dict[str, Any]) -> Taken:
    all_of_it = Taken(source=paper.now if paper else "")
    for name, what in takes.items():
        if paper and what in _kinds:
            one = _kinds[what](call, paper, name, given.get(name))
            all_of_it = Taken({**all_of_it.kept, **one.kept}, {**all_of_it.values, **one.values}, one.source or all_of_it.source)
    return all_of_it


@kind("picture")
def _version(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A version of the sheet by its id. Without one, the version on top, or the one that a failed try started from."""
    version = paper.version(str(given or ""))
    while not given and version.state in ("failed", "stopped") and version.source:
        version = paper.version(version.source)
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id)


def loadable(call: Call, sheet: str, version: str) -> str:
    """The picture of a version, the way ComfyUI's own `LoadImage` names a file in the output folder."""
    return f"{path_of(call, sheet, version).relative_to(call.places.output.resolve()).as_posix()} [output]"
