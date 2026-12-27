from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from ..hub import Call, path_of, sheets


@dataclass(frozen=True)
class Taken:
    """What a card works on beside words. `kept` goes into the sheet, `values` into the graph by the names its recipe binds, `source` is the version it all came from, `size` the width and height of its picture.
    `choice` is the model this picture speaks for, when nobody chose one: a drawing wants another than a photo.
    `says` is added to a bare idea that no AI turned into a prompt, where the words have to agree with what is given."""

    kept: dict[str, Any] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)
    source: str = ""
    size: tuple[int, int] = (0, 0)
    says: str = ""
    choice: str = ""
    tells: dict[str, Any] = field(default_factory=dict)
    """What whoever asked for the drawing should know about what was taken, beside the answer."""

    @property
    def stands_for(self) -> list[str]:
        """What stands in the graph for something the sheet keeps in another way, such as the file of a version or a row of poses. It is no setting."""
        return [name for name, value in self.values.items() if name not in self.kept or self.kept[name] != value]


Kind = Callable[[Call, Any, str, Any], Taken]
_kinds: dict[str, Kind] = {}
_back: dict[str, Callable[[dict[str, Any]], Any]] = {}
_words: dict[str, Callable[[Call, Any], str]] = {}
_as_given: set[str] = set()
_fits: dict[str, Callable[[Any], Any]] = {}
_in_picture: set[str] = set()
_on_purpose: set[str] = set()
_anywhere: set[str] = set()


def kind(name: str, as_given: bool = False, in_picture: bool = False, on_purpose: bool = False, anywhere: bool = False, back: Callable[[dict[str, Any]], Any] | None = None, words: Callable[[Call, Any], str] | None = None, fits: Callable[[Any], Any] | None = None) -> Callable[[Kind], Kind]:
    """Teach the cards to take something new. The function gets the call, the sheet, the name the card uses for it, and what was given, None when nothing was.

    `as_given`: the graph holds the very value the sheet keeps, so one that was changed in the editor is read back from there.
    `in_picture`: it lies in the picture the card takes before it, so the sheet comes with that version on top.
    `on_purpose`: it is only there when somebody gave it for this one drawing, so no model leaves it out without a word.
    `anywhere`: it can also begin an empty sheet; then the function gets no sheet.
    `back`: makes that value again from the values the graph holds, by the names its recipe binds. None when it cannot.
    `fits`: brings a value that is turned before anything is drawn to what the card can do, or raises a Trouble.
    `words`: says that value in the person's language, for a version that comes from the editor of a card without a prompt.
    """

    def register(function: Kind) -> Kind:
        _kinds[name] = function
        if as_given:
            _as_given.add(name)
        if in_picture:
            _in_picture.add(name)
        if on_purpose:
            _on_purpose.add(name)
        if anywhere:
            _anywhere.add(name)
        if back:
            _back[name] = back
        if words:
            _words[name] = words
        if fits:
            _fits[name] = fits
        return function

    return register


def needs_sheet(takes: dict[str, str]) -> bool:
    return any(what in _kinds for what in takes.values())


def given_on_purpose(takes: dict[str, str]) -> set[str]:
    return {name for name, what in takes.items() if what in _on_purpose}


def read_back(takes: dict[str, str], found: dict[str, Any]) -> dict[str, Any]:
    made = {name: _back[what](found) for name, what in takes.items() if what in _back}
    return {**{name: found[name] for name, what in takes.items() if what in _as_given and name in found}, **{name: value for name, value in made.items() if value is not None}}


def fitted(takes: dict[str, str], given: dict[str, Any]) -> dict[str, Any]:
    """What of this the card takes, as it keeps it."""
    return {name: _fits[takes[name]](value) if takes[name] in _fits else value for name, value in given.items() if name in takes}


def in_words(call: Call, takes: dict[str, str], settings: dict[str, Any]) -> str:
    return " ".join(_words[what](call, settings[name]) for name, what in takes.items() if what in _words and settings.get(name))


def take(call: Call, takes: dict[str, str], paper: sheets.Sheet | None, given: dict[str, Any]) -> Taken:
    all_of_it = Taken(source=paper.now if paper else "")
    for name, what in takes.items():
        if what in _kinds and (paper or what in _anywhere):
            one = _kinds[what](call, replace(paper, now=all_of_it.source) if what in _in_picture else paper, name, given.get(name))
            all_of_it = Taken({**all_of_it.kept, **one.kept}, {**all_of_it.values, **one.values}, one.source or all_of_it.source, one.size if one.source else all_of_it.size, one.says or all_of_it.says, one.choice or all_of_it.choice, {**all_of_it.tells, **one.tells})
    return all_of_it


def on_top(paper: sheets.Sheet) -> sheets.Version:
    """The version on top, or the one that a failed try started from. That is the poster itself when the picture under its words was to be changed."""
    version = paper.version()
    while version.state in ("failed", "stopped") and version.source:
        begun = version.settings.get("picture")
        version = next((other for other in paper.versions if other.id == begun), None) or paper.version(version.source)
    return version


@kind("picture")
def _version(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A version of the sheet by its id. Without one, the picture on top."""
    version = paper.version(str(given)) if given else on_top(paper)
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height))


def loadable(call: Call, sheet: str, version: str) -> str:
    """The picture of a version, the way ComfyUI's own `LoadImage` names a file in the output folder."""
    return f"{path_of(call, sheet, version).relative_to(call.places.output.resolve()).as_posix()} [output]"
