"""What a card takes beside the picture on its sheet: a second picture, a clip, a sound."""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

from ..cards import Taken, kind, loadable, shelf
from ..hub import Call, Repair, Trouble, sheets

_SHEET = re.compile(r"([a-z0-9]{4})(?:/(v\d+))?")


@kind("file", as_given=True)
def _file(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A version of any sheet, or a file by its path. It is laid into ComfyUI's input folder, where every loader looks."""
    if not given:
        return Taken()
    said = str(given).strip().strip('"')
    if found := _SHEET.fullmatch(said):
        return Taken({name: said}, {name: loadable(call, found[1], sheets.read(call, found[1]).version(found[2] or "").id)})
    if (call.places.input / said).is_file() and (call.places.input / said).resolve().is_relative_to(call.places.input.resolve()):
        return Taken({name: said}, {name: said})
    path = Path(said)
    if call.door == "page" or not path.is_file():
        raise Trouble("no_such_file", given=said)
    kept = _laid_in(call, path)
    return Taken({name: kept}, {name: kept})


def _laid_in(call: Call, path: Path) -> str:
    stamp = hashlib.sha256(f"{path.resolve()} {path.stat().st_mtime_ns}".encode()).hexdigest()[:8]
    plain = re.sub(r"[^\w.-]+", "_", path.stem)[:40]
    name = f"underlight/{plain}-{stamp}{path.suffix.lower()}"
    target = call.places.input / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    return name


def absent(call: Call, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> None:
    """The file a workflow came with lies on its author's computer. Until somebody gives one, nothing is drawn."""
    graph, bind = card.graph(choice, {}), card.recipe(choice)["bind"]
    for name, what in card.takes.items():
        if what == "file" and not given.get(name):
            node, _, port = bind[name][0].rpartition(".")
            file = str(graph[node]["inputs"][port])
            plain = re.sub(r" \[(input|output)\]$", "", file)
            if not any((folder / plain).is_file() for folder in (call.places.input, call.places.output)):
                raise Trouble("file_needed", Repair("make", {"card": card.id, "settings": {name: "..."}}), name=name, file=Path(plain).name)
