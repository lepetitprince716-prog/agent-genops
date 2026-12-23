"""Some parts of the pack as one small pack of their own, for somebody who wants only those."""
from __future__ import annotations

import json
import posixpath
import re
import shutil
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Trouble, operation, places
from . import placing
from .layers import BUILDERS, pack

_AROUND = ("desk", "doctor", "drawers", "editor", "fonts", "setup", "skills")
"""What the page and the chat need, whatever they show."""
_FIRST = "text_to_picture"
"""An empty table begins with this card, so the page never goes without it."""
_SKILL_OF = {"lora-training": "training"}
_ROOT = ("__init__.py", "nodes.py", "prestartup_script.py", "LICENSE")
_DESK = ("cli.py", "PRIVACY.md")
_WHOLE_LIES_AT = "https://github.com/lepetitprince716-prog/agent-genops/blob/main/"
_TESTS = ("check.py", "ARCHITECTURE.md")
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
        if unknown := [name for name in asked if name not in pack().parts]:
            raise Trouble("not_a_choice", argument="parts", given=", ".join(unknown)[:60], choices=", ".join(sorted(pack().parts - {"dev"})))
        parts = pack().with_all(asked)
        page = tests or bool({"hub", "editor"} & parts)
        if page:
            parts |= pack().with_all({*_AROUND, *pack().cards[_FIRST]["needs"]}, drawing=False)
        cards = tuple(id for id, card in pack().cards.items() if card["part"] in asked or page and id == _FIRST)
        return cls(tuple(asked), frozenset(parts), cards, page, tests)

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
        size = 0
        for name in self.files():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(places.PACK / name, target)
            size += target.stat().st_size
        about = (places.PACK / "pyproject.toml").read_text(encoding="utf-8")
        made = {
            "pyproject.toml": about.replace(f'name = "{placing.FOLDER}"', f'name = "{placing.PIECE}"').replace('DisplayName = "Underlight Sketchiii"', f"DisplayName = \"Underlight Sketchiii: {', '.join(self.asked)}\""),
            "README.md": "\n".join(_readme(part, {path.as_posix() for path in self.files()}) for part in self.asked),
            "piece.json": json.dumps({"asked": self.asked, "parts": sorted(self.parts)}, indent=1) + "\n",
        }
        for name, text in made.items():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        return size + sum(len(text.encode()) for text in made.values())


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
    there = _asked_before(target)
    piece = Piece.of(list(dict.fromkeys([*there, *parts])), tests)
    with tempfile.TemporaryDirectory(prefix=f"{placing.PIECE}.", suffix=".disabled", dir=comfyui.nodes) as draft:
        ready = Path(draft) / placing.PIECE
        size = piece.write(ready)
        before = placing.exchanged(ready, target)
    said = call.say("setup.taken.page" if piece.page else "setup.taken", parts=", ".join(piece.asked), others=len(piece.parts - {*piece.asked}), size=f"{size / 1e6:.1f} MB", folder=str(target))
    return Answer({
        "said": said, "folder": str(target), "came_along": sorted(piece.parts - {*piece.asked}), "cards": list(piece.cards), "older_one": str(before or ""),
        "then": call.say("setup.then.restart", address="http://127.0.0.1:8188/underlight/") if piece.page else call.say("setup.taken.nodes"),
    })


def _asked_before(folder: Path) -> list[Any]:
    try:
        return json.loads((folder / "piece.json").read_text(encoding="utf-8"))["asked"]
    except (OSError, ValueError, KeyError):
        if folder.exists():
            raise Trouble("folder_is_taken", folder=str(folder)) from None
        return []
