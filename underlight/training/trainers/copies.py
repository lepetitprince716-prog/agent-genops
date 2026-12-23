"""The copies of trainers on this computer: ours, and those people brought. They are looked at, never changed."""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...hub import Call, settings
from ..files import read_json
from . import PRACTICE, about, home, is_installed, python_of
from .about import About, House

_NAMES = ("Scripts/python.exe", "python.exe") if os.name == "nt" else ("bin/python", "bin/python3", "python")


@dataclass(frozen=True)
class Copy:
    """`folder` is the one a person knows, `source` the one its programs lie in. `python` is empty when none was found."""

    about: About
    house: str
    folder: Path
    source: Path
    python: Path | None
    version: str
    environment: dict[str, str] = field(default_factory=dict)
    ours: bool = False
    practice: bool = False

    @property
    def name(self) -> str:
        """As the person knows it: a house of another name says so."""
        return f"{self.house} {self.version}".strip()

    def can(self, base: str) -> bool:
        return base in self.about.bases and (self.practice or (self.source / self.about.bases[base].program).is_file())


def known(call: Call, abouts: dict[str, About], look: str = "") -> list[Copy]:
    """All we know of: ours, those a person named before, and what lies in `look`."""
    found = [copy for told in abouts.values() if (copy := installed(call, told))]
    for folder in dict.fromkeys([*([look] if look else []), *settings.read(call).get("training", {}).get("copies", ())]):
        found += [copy for copy in at(abouts, Path(folder)) if all(copy.source != other.source for other in found)]
    return found


def remember(call: Call, folder: Path) -> None:
    there = settings.read(call).get("training", {}).get("copies", [])
    if str(folder) not in there:
        settings.change(call, "training", copies=[str(folder), *there][:20])


def installed(call: Call, told: About) -> Copy | None:
    """The copy we fetched ourselves."""
    folder = home(call) / told.name
    if not told.fetch or not is_installed(call, told.name):
        return None
    house = next((house for house in told.houses if house.name == told.name), told.houses[0])
    return Copy(told, told.name, folder, folder / "source", python_of(folder), told.fetch["version"], house.environment, ours=True)


def practising() -> dict[str, Any]:
    return json.loads((PRACTICE / "speaks.json").read_text(encoding="utf-8"))


def stand_in(abouts: dict[str, About]) -> Copy:
    """In a rehearsal the stand-in takes the place of the trainer whose files it writes."""
    told = abouts[practising()["trainer"]]
    return Copy(told, told.name, PRACTICE, PRACTICE, Path(sys.executable), told.fetch["version"], practice=True)


def at(abouts: dict[str, About], folder: Path) -> list[Copy]:
    """The trainers in this folder. Somebody may name the folder of the programs instead of the house around it."""
    for place in (folder, *folder.parents[:2]):
        found = [copy for told in abouts.values() if (copy := _in(told, place)) and (place == folder or copy.source == folder)]
        if found:
            return found
    return []


def _in(told: About, folder: Path) -> Copy | None:
    for house in sorted(told.houses, key=lambda house: -len(house.marks)):
        if house.marks and all((folder / mark).exists() for mark in house.marks):
            source = folder / house.inside if house.inside else folder
            return Copy(told, house.name, folder, source, _python(house, folder, source), _version(house, folder), house.environment)
    return None


def _python(house: House, folder: Path, source: Path) -> Path | None:
    places = [root / place for place in house.pythons for root in dict.fromkeys((folder, source))]
    return next((Path(os.path.abspath(place / name)) for place in places for name in _NAMES if (place / name).is_file()), None)


def _version(house: House, folder: Path) -> str:
    """Each place is `file`, `file:dotted.key` or `file~pattern`; the first that tells counts."""
    for place in house.version:
        file, mark, inside = re.fullmatch(r"([^:~]+)([:~]?)(.*)", place).groups()
        try:
            text = (folder / file).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        if mark == ":":
            told = _key(folder / file, text, inside)
        elif mark == "~":
            told = (re.search(inside, text) or ("", ""))[1]
        else:
            told = text.strip().splitlines()[0] if text.strip() else ""
        if told := re.sub(r"^v(?=\d)", "", str(told or "").strip())[:40]:
            return told
    return ""


def _key(file: Path, text: str, key: str) -> Any:
    *above, name = key.split(".")
    if file.suffix == ".json":
        node = read_json(file)
        for part in (*above, name):
            node = node.get(part) if isinstance(node, dict) else None
        return node
    # The one line of a TOML file that is wanted; Python 3.10 has no reader of its own.
    section = re.search(rf"(?ms)^\[{re.escape('.'.join(above))}\]\s*$(.*?)(?=^\[|\Z)", text)
    found = re.search(rf"""(?m)^{re.escape(name)}\s*=\s*["']([^"']+)["']""", section[1] if section else "")
    return found[1] if found else ""
