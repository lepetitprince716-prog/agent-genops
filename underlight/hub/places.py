from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .parsing import whole

PACK = Path(__file__).resolve().parents[1]
IS_PIECE = (PACK / "piece.json").is_file()
"""Somebody took one part alone."""
_LAST_START = PACK / ".state" / "last_start.json"
_lock = threading.RLock()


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
    """How this ComfyUI was started last time, so that a door outside it can find it or start it again. `noted`: when that was written down."""

    url: str
    pid: int
    python: str
    arguments: tuple[str, ...]
    folder: str
    places: Places
    noted: float = 0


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


def move_to(port: int) -> None:
    """Start on another port from now on."""
    note = json.loads(_LAST_START.read_text(encoding="utf-8"))
    words = note["arguments"]
    if "--port" in words:
        words[words.index("--port") + 1] = str(port)
    else:
        words += ["--port", str(port)]
    note["url"] = f"{note['url'].rsplit(':', 1)[0]}:{port}"
    write(_LAST_START, json.dumps(note, ensure_ascii=False, indent=1))


def last_start() -> LastStart | None:
    try:
        note, noted = json.loads(_LAST_START.read_text(encoding="utf-8")), _LAST_START.stat().st_mtime
    except (OSError, ValueError):
        return None
    models = {name: tuple(Path(p) for p in found) for name, found in note["models"].items()}
    places = Places(PACK, Path(note["comfy"]), Path(note["user"]), Path(note["input"]), Path(note["output"]), models)
    return LastStart(note["url"], note["pid"], note["python"], tuple(note["arguments"]), note["folder"], places, noted)


def write(path: Path, text: str) -> None:
    """Replace a file in one step and keep the one before it, so that a damaged file costs one change at most. Without room for both nothing is replaced."""
    with _lock, drafted(path) as draft:
        with draft.open("wb") as file:
            file.write(whole(text).encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        if path.is_file():
            with drafted(_before(path)) as copy:
                patiently(lambda: shutil.copy2(path, copy))


@contextmanager
def drafted(path: Path) -> Iterator[Path]:
    """A name beside `path` to write under. What was written there takes its place in one step, and goes away when something went wrong. An error names `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.new")
    try:
        yield draft
        patiently(lambda: os.replace(draft, path))
    except BaseException as error:
        with suppress(OSError):
            draft.unlink()
        if isinstance(error, OSError) and error.filename:
            error.filename, error.filename2 = str(path), None
        raise


def read(path: Path) -> Any:
    """The JSON in a file that `write` wrote. A damaged one is set aside as `.damaged` and the one before it returns."""
    with _lock:
        try:
            return json.loads(patiently(lambda: path.read_text(encoding="utf-8")))
        except ValueError:
            before = json.loads(_before(path).read_text(encoding="utf-8"))
            os.replace(path, path.with_name(path.name + ".damaged"))
            shutil.copy2(_before(path), path)
            return before


class ForNow(tempfile.TemporaryDirectory):
    """A temporary folder. What another program still holds stays behind without a word. Python promises that with
    `ignore_cleanup_errors`, and still raises for a file that Windows is about to remove; Python 3.10 never comes to an
    end with a folder that is held."""

    def __init__(self, **given: Any) -> None:
        if given.get("dir"):
            Path(given["dir"]).mkdir(parents=True, exist_ok=True)
        super().__init__(ignore_cleanup_errors=True, **given)

    def cleanup(self) -> None:
        try:
            super().cleanup()
        except (OSError, RecursionError):
            shutil.rmtree(self.name, ignore_errors=True)


def _before(path: Path) -> Path:
    return path.with_name(path.name + ".before")


def patiently(act: Any) -> Any:
    """Windows refuses to replace or open a file while another program, often a virus scanner, holds it for a moment."""
    for left in range(20, -1, -1):
        try:
            return act()
        except PermissionError:
            if not left:
                raise
            time.sleep(0.05)
