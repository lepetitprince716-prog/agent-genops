"""Blender on this computer: found, given work in the background, opened for the person, and heard whenever they save there. A file goes there
and comes back; nothing listens on any port, and nothing written in the file is run."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..hub import Trouble

_PATIENCE = 90
_LONGEST = 24 * 3600
_open: dict[str, subprocess.Popen] = {}


def find() -> Path | None:
    """The newest Blender on this computer."""
    if named := os.environ.get("UNDERLIGHT_BLENDER"):
        return Path(named) if Path(named).is_file() else None
    found: list[Path] = []
    for folder in filter(None, (os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA") and f"{os.environ['LOCALAPPDATA']}/Programs")):
        found += sorted(Path(folder).glob("Blender Foundation/Blender */blender.exe"), key=_version, reverse=True)
        found += Path(folder).parent.glob("Program Files (x86)/Steam/steamapps/common/Blender/blender.exe")
    found += Path("/Applications").glob("Blender*.app/Contents/MacOS/Blender")
    on_path = shutil.which("blender")
    return next((path for path in [*found, *([Path(on_path)] if on_path else [])] if path.is_file()), None)


def _version(path: Path) -> list[int]:
    return [int(part) for part in path.parent.name.split()[-1].split(".") if part.isdigit()]


def show(source: Path, changed: Callable[[Path], None]) -> None:
    """Opens Blender on the person's screen. Whenever they save there, `changed` is called with the file."""
    apart = {"creationflags": subprocess.DETACHED_PROCESS} if sys.platform == "win32" else {"start_new_session": True}
    _open[str(source)] = running = subprocess.Popen([str(_blender()), "--disable-autoexec", str(source)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)
    threading.Thread(target=watch, args=(source, changed, lambda: running.poll() is None), name="underlight blender", daemon=True).start()


def is_open(source: Path) -> bool:
    known = _open.get(str(source))
    return known is not None and known.poll() is None


def watch(source: Path, changed: Callable[[Path], None], going_on: Callable[[], bool], every: float = 0.7) -> None:
    seen, until = _stamp(source), time.monotonic() + _LONGEST
    while time.monotonic() < until:
        still = going_on()
        now = _stamp(source)
        if now and now != seen:
            time.sleep(every / 2)
            if _stamp(source) != now:
                continue
            seen = now
            try:
                changed(source)
            except (Trouble, OSError, ValueError):
                pass
        if not still:
            return
        time.sleep(every)


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        told = path.stat()
        return told.st_mtime_ns, told.st_size
    except OSError:
        return None


def _blender() -> Path:
    found = find()
    if found is None:
        raise Trouble("no_blender", page="https://www.blender.org/download/")
    return found


def run(words: list[str]) -> None:
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        done = subprocess.run([str(_blender()), "--background", "--python-exit-code", "7", *words], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_PATIENCE, **quiet)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Trouble("blender_failed", detail=str(error)[:200]) from None
    if done.returncode:
        raise Trouble("blender_failed", detail=next((line for line in reversed((done.stderr + done.stdout).splitlines()) if "Error" in line), f"exit code {done.returncode}")[:200])
