"""The copies of trainers on this computer: ours, and those people brought. They are looked at, never changed."""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ...hub import Call, settings
from ..files import read_json
from . import PRACTICE, about, home, is_installed, python_of
from .about import About, House

_NAMES = ("Scripts/python.exe", "python.exe") if os.name == "nt" else ("bin/python", "bin/python3", "python")
_STARTS = {".bat", ".cmd", ".ps1", ".sh"}
_MANY = 400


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
    chosen = settings.read(call).get("training", {})
    for folder in dict.fromkeys([*([look] if look else []), *chosen.get("copies", ())]):
        found += [_with_python(copy, chosen.get("pythons", {})) for copy in at(abouts, Path(folder)) if all(copy.source != other.source for other in found)]
    return found


def _with_python(copy: Copy, seen: dict[str, str]) -> Copy:
    """Its folder shows none, but a program of it was running with one."""
    python = Path(seen.get(str(copy.folder)) or "-")
    return replace(copy, python=python) if copy.python is None and python.is_file() else copy


def look_everywhere(call: Call, abouts: dict[str, About]) -> list[Copy]:
    """What was found is remembered, so that nobody has to look twice."""
    from . import finding

    ours = home(call)
    found = [copy for copy in finding.everywhere(abouts) if ours not in copy.folder.parents]
    for copy in reversed(found):
        remember(call, copy.folder)
    if pythons := {str(copy.folder): str(copy.python) for copy in found if copy.python}:
        settings.change(call, "training", pythons=pythons)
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
    """The trainers in this folder. Somebody may name the folder of the programs, and the house around it is the one they know."""
    for place in (*folder.parents[:2], folder):
        found = [copy for told in abouts.values() if (copy := copy_in(told, place)) and (place == folder or copy.source == folder)]
        if found:
            return found
    return []


def copy_in(told: About, folder: Path) -> Copy | None:
    for house in sorted(told.houses, key=lambda house: -len(house.marks)):
        if house.marks and all((folder / mark).exists() for mark in house.marks):
            source = Path(os.path.normpath(folder / house.inside))
            return Copy(told, house.name, folder, source, _python(house, folder, source) or _beside(folder), _version(house, folder), house.environment)
    return None


def _python(house: House, folder: Path, source: Path) -> Path | None:
    places = [root / place for place in house.pythons for root in dict.fromkeys((folder, source))]
    return next(filter(None, map(python_in, places)), None)


def python_in(place: Path) -> Path | None:
    return next((Path(os.path.abspath(place / name)) for name in _NAMES if (place / name).is_file()), None)


def _beside(folder: Path) -> Path | None:
    """Somebody keeps the Python elsewhere. The file they start the trainer with says where; one beside the folder has to name the folder."""
    for place in (folder, folder.parent):
        try:
            starts = [file for file in sorted(place.iterdir())[:_MANY] if file.suffix.lower() in _STARTS and file.stat().st_size < 1 << 16]
            texts = [_text(file) for file in starts]
        except OSError:
            continue
        for text in texts:
            if place == folder or re.search(rf"(?<![\w-]){re.escape(folder.name)}(?![\w-])", text, re.I):
                if python := _named_in(text, place):
                    return python
    return None


def _text(file: Path) -> str:
    """Start files are written in whatever letters that Windows uses."""
    raw = file.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("oem" if os.name == "nt" else "utf-8", errors="replace")


def _named_in(text: str, here: Path) -> Path | None:
    known = {"~dp0": f"{here}/", "cd": str(here), "psscriptroot": str(here), **{name.lower(): value for name, value in os.environ.items() if name != "_"}}  # In PowerShell $_ is something else.

    def filled(word: str) -> str:
        return re.sub(r"%~dp0|%(\w+)%|\$(?:env:)?\{?(\w+)\}?", lambda hit: known.get((hit[1] or hit[2] or "~dp0").lower(), hit[0]), word)

    for line in text.splitlines():
        if re.match(r"\s*(@?rem\b|::|#)", line, re.I):
            continue
        if given := re.match(r"""\s*@?(?:set\s+"?|export\s+|\$)(\w+)\s*=\s*["']?([^"'\r\n]*)""", line, re.I):
            known[given[1].lower()] = filled(given[2].strip())
        if (conda := re.search(r"conda(?:\.bat)?\s+activate\s+\"?([^\s\"&]+)", line)) and (python := _conda(conda[1])):
            return python
        for quoted, bare in re.findall(r"""["']([^"']+)["']|([^\s"'=&|]+)""", line):
            path = Path(os.path.normpath(here / filled(quoted or bare)))
            if re.fullmatch(r"(?i)activate(\.bat|\.ps1)?", path.name):
                path = path.with_name("python.exe" if os.name == "nt" else "python")
            if re.fullmatch(r"(?i)pythonw?[\d.]*(\.exe)?", path.name) and path.is_file():
                return path.with_name("python.exe") if path.name.lower() == "pythonw.exe" else path
    return None


def _conda(name: str) -> Path | None:
    try:
        there = (Path.home() / ".conda" / "environments.txt").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    return next((python for line in there if line.strip() and name in (Path(line.strip()).name, line.strip()) and (python := python_in(Path(line.strip())))), None)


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
