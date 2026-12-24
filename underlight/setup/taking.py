"""Some parts of the pack as one small pack of their own, for somebody who wants only those."""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
import shutil
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from ..hub import Answer, Call, Repair, Trouble, operation, places
from ..models import told_size
from . import placing
from .layers import BUILDERS, pack

_AROUND = ("desk", "doctor", "drawers", "editor", "fonts", "setup", "skills")
"""What the page and the chat need, whatever they show."""
_FIRST = "text_to_picture"
"""An empty table begins with this card, so the page never goes without it."""
_SKILL_OF = {"lora-training": "training"}
_ROOT = ("__init__.py", "nodes.py", "prestartup_script.py", "LICENSE", "NOTICE")
_DESK = ("cli.py", "PRIVACY.md")
_WHOLE_LIES_AT = "https://github.com/lepetitprince716-prog/agent-genops/blob/main/"
_TESTS = ("check.py", "ARCHITECTURE.md")
_ON_FOREIGN_NODES = {"editor/drawers.js": "drawers"}
"""What puts a button on the nodes of others is only for who asked for that part."""
_NOTE = "piece.json"
_NOT_KEPT = {"__pycache__", ".state"}
_TO_READ = ("fonts", "skills")
"""Neither nodes nor Python: files that somebody else opens."""
_IN_PYTHON = """
```python
import importlib, sys
sys.path.insert(0, "{nodes}")
{part} = importlib.import_module("{piece}.{part}")
```
"""
_NOT_NEEDED = ("canvas/cwc/docs/", "canvas/cwc/showcase/", "canvas/cwc/tools/")


@dataclass(frozen=True)
class Piece:
    asked: tuple[str, ...]
    parts: frozenset[str]
    cards: tuple[str, ...]
    page: bool
    tests: bool

    @classmethod
    def of(cls, asked: list[str], tests: bool = False) -> Piece:
        parts = pack().with_all(asked)
        page = tests or bool({"hub", "editor"} & parts)
        if page:
            parts |= pack().with_all({*_AROUND, *pack().cards[_FIRST]["needs"]}, drawing=False)
        cards = tuple(id for id, card in pack().cards.items() if card["part"] in asked or page and id == _FIRST)
        return cls(tuple(asked), frozenset(parts), cards, page, tests)

    @property
    def has_nodes(self) -> bool:
        return not self.parts.isdisjoint(pack().nodes.values())

    def files(self) -> Iterator[Path]:
        for name in (*_ROOT, *(_DESK if self.page else ()), *(_TESTS if self.tests else ())):
            if (places.PACK / name).is_file():
                yield Path(name)
        for part in ("locales", *sorted(self.parts)):
            for path in sorted((places.PACK / part).rglob("*")):
                if path.is_file() and self._takes(name := path.relative_to(places.PACK)):
                    yield name

    def _takes(self, name: Path) -> bool:
        said, parts = name.as_posix(), name.parts
        if _ON_FOREIGN_NODES.get(said, "") not in ("", *self.asked):
            return False
        tested = name.with_name(name.name.removeprefix("test_")).as_posix()
        if "__pycache__" in parts or said.startswith(BUILDERS) or tested.startswith(BUILDERS) or not self.tests and said.startswith(_NOT_NEEDED):
            return False
        if not self.tests and (name.name.startswith("test_") or "tests" in parts or "samples" in parts):
            return False
        if parts[0] == "cards" and len(parts) > 2:
            return self._shows(parts[1]) or (places.PACK / "cards" / parts[1] / "__init__.py").is_file() and (name.suffix == ".py" or parts[2] == "texts")
        return parts[0] != "skills" or _SKILL_OF.get(parts[1], "skills") in self.parts

    def _shows(self, folder: str) -> bool:
        lies = places.PACK / "cards" / folder
        if (lies / "card.json").is_file():
            return folder in self.cards
        if (lies / "entry.json").is_file():
            opens = json.loads((lies / "entry.json").read_text(encoding="utf-8"))["opens"]
            return opens in self.cards or opens == "save_as" and "export" in self.asked
        return True

    def write(self, folder: Path) -> int:
        """Returns how many bytes it is."""
        written = []
        for name in self.files():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(places.PACK / name, target)
            written.append(name.as_posix())
        about = (places.PACK / "pyproject.toml").read_text(encoding="utf-8")
        made = {
            "pyproject.toml": about.replace(f'name = "{placing.FOLDER}"', f'name = "{placing.PIECE}"').replace('DisplayName = "Underlight Sketchiii"', f"DisplayName = \"Underlight Sketchiii: {', '.join(self.asked)}\""),
            "README.md": "\n".join(_readme(part, {*written}) + ("" if self.page or self.has_nodes or part in _TO_READ else _IN_PYTHON.format(part=part, piece=placing.PIECE, nodes="<ComfyUI>/custom_nodes")) for part in self.asked),
        }
        for name, text in made.items():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        ours = {name: _mark(folder / name) for name in (*written, *made)}
        (folder / _NOTE).write_text(json.dumps({"asked": self.asked, "parts": sorted(self.parts), "tests": self.tests, "files": ours}, indent=1) + "\n", encoding="utf-8", newline="\n")
        return sum((folder / name).stat().st_size for name in (*ours, _NOTE))


@dataclass(frozen=True)
class Before:
    """What lies there from an earlier time. `added` and `changed` are files of the person who builds on it."""

    asked: tuple[str, ...] = ()
    tests: bool = False
    added: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()

    @classmethod
    def at(cls, folder: Path) -> Before:
        if not folder.exists():
            return cls()
        try:
            note = json.loads((folder / _NOTE).read_text(encoding="utf-8"))
            ours, asked = note["files"], tuple(note["asked"])
        except (OSError, ValueError, KeyError):
            raise Trouble("folder_is_taken", folder=str(folder)) from None
        lie = {name.as_posix(): folder / name for path in sorted(folder.rglob("*")) if path.is_file() and _NOT_KEPT.isdisjoint((name := path.relative_to(folder)).parts)}
        return cls(asked, note["tests"], tuple(name for name in lie if name not in ours and name != _NOTE), tuple(name for name, path in lie.items() if name in ours and _mark(path) != ours[name]))

    def bring(self, old: Path, new: Path) -> tuple[list[str], list[str]]:
        """What somebody added comes along, unless a file of ours has that name now. Returns what came and what stayed behind."""
        stays = [*self.changed, *(name for name in self.added if (new / name).exists())]
        comes = [name for name in self.added if name not in stays]
        told = list(dict.fromkeys(_new_folder(name, new) for name in comes))
        for name in comes:
            (new / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old / name, new / name)
        return told, stays


def _new_folder(name: str, there: Path) -> str:
    """The folder somebody made, for all that lies in it."""
    return next((f"{folder.as_posix()}/" for folder in reversed(Path(name).parents[:-1]) if not (there / folder).exists()), name)


def _mark(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()[:16]


def _readme(part: str, there: set[str]) -> str:
    """The words of a part, one folder further up than they were written for. What did not come along is read where the whole pack lies."""
    path = places.PACK / part / "README.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else f"# {part}\n"

    def here(link: re.Match[str]) -> str:
        path = posixpath.normpath(f"{places.PACK.name}/{part}/{link[1]}")
        inside = path.partition("/")[2]
        return f"]({inside}" if inside in there else f"]({_WHOLE_LIES_AT}{path.replace(places.PACK.name, 'underlight', 1) if inside and path.startswith(places.PACK.name + '/') else path}"

    return re.sub(r"\]\((?!https?:|#|/)([^)#]+)", here, text)


@operation(doors=("chat", "shell"), offline=True, writes=True, asks=lambda call, parts, into, tests=False: {"parts": ", ".join(parts), "folder": into} if call.door == "chat" else None)
def take(
    call: Call,
    parts: Annotated[list[str], "The parts by their folders in underlight/, such as circle or poster."],
    into: Annotated[str, "A ComfyUI folder."],
    tests: Annotated[bool, "Their tests come along, for somebody who goes on building."] = False,
) -> Answer:
    """Copy only some parts of Underlight, with what they lean on, into another ComfyUI as one small pack. Parts taken there earlier stay."""
    comfyui = placing.comfyui_in(into)
    target, whole = comfyui.nodes / placing.PIECE, comfyui.nodes / placing.WHOLE
    if whole.exists():
        raise Trouble("whole_pack_is_there", folder=str(whole))
    before = Before.at(target)
    piece = Piece.of(list(dict.fromkeys([*before.asked, *_known(call, parts, into)])), tests or before.tests)
    with tempfile.TemporaryDirectory(prefix=f"{placing.PIECE}.", suffix=".disabled", dir=comfyui.nodes) as draft:
        ready = Path(draft) / placing.PIECE
        size = piece.write(ready)
        came, stayed = before.bring(target, ready)
        older = placing.exchanged(ready, target)
    said = call.say("setup.taken.page" if piece.page else "setup.taken", parts=", ".join(piece.asked), others=len(piece.parts - {*piece.asked}), size=told_size(size), folder=str(target))
    return Answer({
        "said": said, "folder": str(target), "came_along": sorted(piece.parts - {*piece.asked}), "cards": list(piece.cards), "older_one": str(older or ""),
        **({"yours": call.say("setup.taken.yours", files=_listed(came))} if came else {}), **({"yours_not_taken_over": call.say("setup.taken.changed", files=_listed(stayed), folder=str(older))} if stayed else {}),
        "then": _then(call, piece, target),
    })


def _then(call: Call, piece: Piece, folder: Path) -> str:
    if piece.page:
        return call.say("setup.then.restart", address="http://127.0.0.1:8188/underlight/")
    if piece.has_nodes:
        return call.say("setup.taken.nodes")
    if to_read := [part for part in piece.asked if part in _TO_READ]:
        return call.say("setup.taken.files", folder=", ".join(str(folder / part) for part in to_read))
    return call.say("setup.taken.python", lines="".join(_IN_PYTHON.format(part=part, piece=placing.PIECE, nodes=folder.parent.as_posix()) for part in piece.asked).replace("```python", "").replace("```", "").strip())


def _listed(files: list[str]) -> str:
    return ", ".join(files[:8]) + (f" +{len(files) - 8}" if files[8:] else "")


def _known(call: Call, parts: list[str], into: str) -> list[str]:
    """A part is asked for by its folder. Whoever names what they want to do hears which part does it."""
    unknown = [name for name in parts if name not in pack().parts]
    if not unknown:
        return parts
    meant = {name: list(dict.fromkeys(card["part"] for card in pack().cards.values() if name.casefold() in card["wishes"] | {call.say(f"card.{card['id']}.name").casefold()})) for name in unknown}
    if all(meant.values()):
        instead = list(dict.fromkeys(part for name in parts for part in meant.get(name, [name])[:1]))
        raise Trouble("part_has_another_name", Repair("take", {"parts": instead, "into": into}), given=", ".join(unknown), nearest=", ".join(_with_its_cards(call, part) for part in dict.fromkeys(part for found in meant.values() for part in found)))
    raise Trouble("not_a_choice", argument="parts", given=", ".join(unknown)[:60], choices=", ".join(_with_its_cards(call, part) for part in sorted(pack().parts - {"dev"})))


def _with_its_cards(call: Call, part: str) -> str:
    cards = [call.say(f"card.{card['id']}.name") for card in pack().cards.values() if card["part"] == part]
    return f"{part} ({', '.join(cards)})" if cards else part
