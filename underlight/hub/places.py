from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
_LAST_START = PACK / ".state" / "last_start.json"


@dataclass(frozen=True)
class Places:
    pack: Path
    comfy: Path
    user: Path
    input: Path
    output: Path
    models: dict[str, tuple[Path, ...]]

    @property
    def data(self) -> Path:
        return self.user / "underlight"


@dataclass(frozen=True)
class LastStart:
    """How this ComfyUI was started last time, so that a door outside it can find it or start it again."""

    url: str
    pid: int
    python: str
    arguments: tuple[str, ...]
    folder: str
    places: Places


def inside() -> Places:
    import folder_paths

    return Places(
        pack=PACK,
        comfy=Path(folder_paths.__file__).resolve().parent,
        user=Path(folder_paths.get_user_directory()),
        input=Path(folder_paths.get_input_directory()),
        output=Path(folder_paths.get_output_directory()),
        models={name: tuple(Path(p) for p in found[0]) for name, found in folder_paths.folder_names_and_paths.items() if name != "custom_nodes"},
    )


def guessed() -> Places:
    """Before the first start: the usual layout, two folders above `custom_nodes/<this pack>`."""
    comfy = PACK.parents[1]
    models = comfy / "models"
    kinds = {p.name: (p,) for p in models.iterdir() if p.is_dir()} if models.is_dir() else {}
    return Places(PACK, comfy, comfy / "user", comfy / "input", comfy / "output", kinds)


def remember(url: str, places: Places) -> None:
    _LAST_START.parent.mkdir(exist_ok=True)
    note = {
        "url": url, "pid": os.getpid(), "python": sys.executable, "arguments": sys.orig_argv[1:], "folder": os.getcwd(),
        "comfy": str(places.comfy), "user": str(places.user), "input": str(places.input), "output": str(places.output),
        "models": {name: [str(p) for p in found] for name, found in places.models.items()},
    }
    write(_LAST_START, json.dumps(note, ensure_ascii=False, indent=1))


def last_start() -> LastStart | None:
    try:
        note = json.loads(_LAST_START.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    models = {name: tuple(Path(p) for p in found) for name, found in note["models"].items()}
    places = Places(PACK, Path(note["comfy"]), Path(note["user"]), Path(note["input"]), Path(note["output"]), models)
    return LastStart(note["url"], note["pid"], note["python"], tuple(note["arguments"]), note["folder"], places)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".new")
    draft.write_text(text, encoding="utf-8", newline="\n")
    os.replace(draft, path)
