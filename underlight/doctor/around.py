from __future__ import annotations

import os
import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import machine
from ..hub import Call, places
from ..setup import starting
from . import diary


@dataclass(frozen=True)
class Engine:
    """The ComfyUI and the PyTorch in use. Empty where it cannot be told."""

    comfy: str = ""
    torch: str = ""
    python: str = ""
    packages: Path | None = None


class Around:
    """What the checks look at. Everything is read once, when the first check asks for it."""

    def __init__(self, call: Call) -> None:
        self.call = call
        self._kept: dict[str, Any] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._lock = threading.Lock()

    def again(self) -> Around:
        """The same computer, looked at afresh. What takes seconds to read and cannot have changed is kept."""
        fresh = Around(self.call)
        fresh._kept = {name: kept for name, kept in self._kept.items() if name in ("computer", "engine", "nodes")}
        return fresh

    @property
    def running(self) -> bool:
        return self.call.comfy is not None

    @property
    def computer(self) -> machine.Machine:
        return self.once("computer", lambda: machine.look(seconds=5))

    @property
    def last(self) -> places.LastStart | None:
        return self.once("last", places.last_start)

    @property
    def engine(self) -> Engine:
        return self.once("engine", self._engine)

    def _engine(self) -> Engine:
        comfy = _version(self.call.places.comfy / "comfyui_version.py")
        if self.last is None:
            return Engine(comfy)
        home = Path(self.last.python).parent
        places_to_look = [home / "Lib" / "site-packages", home.parent / "Lib" / "site-packages", *home.parent.glob("lib/python3*/site-packages")]
        packages = next((p for p in places_to_look if (p / "torch").is_dir()), None)
        python = next((p.name[len("python3"):].split(".")[0].split("_")[0] for p in home.glob("python3*.dll") if p.stem != "python3"), "")
        return Engine(comfy, _version(packages / "torch" / "version.py") if packages else "", f"3.{python}" if python else "", packages)

    @property
    def start(self) -> diary.Start | None:
        return self.once("start", diary.read)

    @property
    def window(self) -> str:
        """What this ComfyUI wrote into its window, as far as anybody kept it."""
        return self.once("window", self._window)

    def _window(self) -> str:
        kept = starting.window(starting.log_file(self.call.places))
        whole = kept.text if kept and (self.start is None or kept.at >= self.start.began) else ""
        # ComfyUI itself remembers its last 300 pieces.
        pieces = list(getattr(sys.modules.get("app.logger"), "logs", None) or ())
        return f"{whole}\n{''.join(piece['m'] for piece in pieces)}"

    @property
    def pack_folders(self) -> list[str]:
        folder_paths = sys.modules.get("folder_paths")
        if folder_paths:
            return folder_paths.get_folder_paths("custom_nodes")
        return self.start.folders if self.start else [str(places.PACK.parent)]

    @property
    def packs(self) -> dict[str, Path]:
        """The folders and files ComfyUI loads as node packs, without our own."""
        found = self.once("packs", lambda: diary.packs(self.pack_folders))
        return {name: path for name, path in found.items() if path.resolve() != places.PACK.resolve()}

    @property
    def files(self) -> dict[Path, int]:
        """Every file in ComfyUI's model folders, with its size."""
        return self.once("files", self._model_files)

    def _model_files(self) -> dict[Path, int]:
        found: dict[Path, int] = {}
        for folder in {folder for several in self.call.places.models.values() for folder in several}:
            for top, _, names in os.walk(folder):
                for name in names:
                    path = Path(top, name)
                    try:
                        found[path] = path.stat().st_size
                    except OSError:
                        continue
        return found

    def file_named(self, name: str) -> Path | None:
        """The model file that a graph means by this name."""
        tail = name.replace("\\", "/").lower()
        return next((path for path in self.files if path.as_posix().lower().endswith("/" + tail)), None)

    def kind_of(self, path: Path) -> str:
        """The kind of model folder a file lies in, such as `vae`."""
        return next((kind for kind, folders in self.call.places.models.items() if any(path.is_relative_to(f) for f in folders)), "")

    @property
    def nodes(self) -> dict[str, Any]:
        """Every node ComfyUI knows right now."""
        return self.once("nodes", lambda: self.call.running().get("/object_info", timeout=8))

    @property
    def card_free(self) -> bool:
        seen = self.computer.graphics
        return not isinstance(seen, machine.Unknown) and any(isinstance(g.busy, machine.Busy) and not g.busy.in_use for g in seen.gpus)

    def forget(self, name: str) -> None:
        """Read this again the next time a check asks."""
        self._kept.pop(name, None)

    def once(self, name: str, read: Callable[[], Any]) -> Any:
        with self._lock:
            lock = self._locks.setdefault(name, threading.Lock())
        with lock:
            if name not in self._kept:
                self._kept[name] = read()
            return self._kept[name]


def _version(file: Path) -> str:
    try:
        found = re.search(r"""^__version__\s*(?::\s*\w+\s*)?=\s*['"]([^'"]+)""", file.read_text(encoding="utf-8"), re.M)
    except OSError:
        return ""
    return found[1] if found else ""
