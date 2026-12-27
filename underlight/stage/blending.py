"""Blender on this computer: found, given work in the background, opened for the person, and heard whenever they save there. A file goes there
and comes back; nothing listens on any port, and nothing written in the file is run."""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from itertools import count
from pathlib import Path

from ..hub import Call, Repair, Trouble, settings, sheets

log = logging.getLogger(__name__)
_PATIENCE = 90
_LONGEST = 24 * 3600
_A_MOMENT = 2.5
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


def show(source: Path, changed: Callable[[Path], object], wrong: Callable[[Exception], None]) -> None:
    """Opens Blender on the person's screen. Whenever they save there, `changed` is called with the file, and `wrong` with what it raised."""
    apart = {"creationflags": subprocess.DETACHED_PROCESS} if sys.platform == "win32" else {"start_new_session": True}
    _open[str(source)] = running = subprocess.Popen([str(_blender()), "--disable-autoexec", str(source)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)
    threading.Thread(target=watch, args=(source, changed, lambda: running.poll() is None, wrong), name="underlight blender", daemon=True).start()


def is_open(source: Path) -> bool:
    known = _open.get(str(source))
    return known is not None and known.poll() is None


def changed_there(file: Path) -> bool:
    """Whether somebody saved in Blender while nobody here was listening."""
    return file.is_file() and _noted(file, ".seen") != str(file.stat().st_mtime_ns)


def seen_there(file: Path, stood: int = 0) -> None:
    """What was saved until then has come back."""
    file.with_suffix(".seen").write_text(str(stood or file.stat().st_mtime_ns), "utf-8")


def made_here(file: Path) -> None:
    """Nobody has worked on it yet."""
    seen_there(file)
    file.with_suffix(".made").write_text(str(file.stat().st_mtime_ns), "utf-8")


def bring_first(call: Call, sheet: str, file: Path, bring: Callable[[Path], object]) -> None:
    """What was saved while nobody listened comes back before the file is opened anew. What cannot be read stays beside the new file, and the sheet says so."""
    if not changed_there(file):
        return
    try:
        bring(file)
    except Trouble as trouble:
        did_not_come(call, sheet, trouble)


def make_way(file: Path) -> None:
    """Not everything somebody makes in Blender can come back, so a file they saved is never written over. It stays beside the new one."""
    if not file.is_file() or _noted(file, ".made") == str(file.stat().st_mtime_ns):
        return
    aside = next(path for number in count(1) if not (path := file.with_name(f"{file.stem} {number}.blend")).exists())
    file.rename(aside)


def _noted(file: Path, note: str) -> str:
    try:
        return file.with_suffix(note).read_text("utf-8")
    except OSError:
        return ""


def brought(call: Call, sheet: str, again: str, bring: Callable[[], sheets.Version | None]) -> sheets.Version | None:
    """What `bring` reads out of the Blender file. `again` is the operation that reads it once more."""
    try:
        return bring()
    except Exception as error:
        why = error if isinstance(error, Trouble) else Trouble("our_fault", operation=again, detail=f"{type(error).__name__}: {error}"[:200])
        if why is not error:
            log.exception("%s failed", again)
        raise Trouble("not_from_blender", Repair(again, {"sheet": sheet}), why={"text": f"trouble.{why.code}", **why.facts}) from error


def did_not_come(call: Call, sheet: str, trouble: Trouble) -> None:
    """Nobody waits for an answer when somebody saves in Blender, so what went wrong lies on the sheet, once, until a save arrives."""
    try:
        has_come(call, sheet)
        paper = sheets.read(call, sheet)
    except Trouble:
        return
    sheets.add(call, sheet, card="", choice="", idea=paper.version().idea, touched=("blender",), source=paper.now, state="failed", trouble=trouble.told(settings.language(call)))


def has_come(call: Call, sheet: str) -> None:
    last = sheets.read(call, sheet).versions[-1]
    if last.state == "failed" and "blender" in last.touched:
        sheets.take_out(call, sheet, last.id, {})


def watch(source: Path, changed: Callable[[Path], object], going_on: Callable[[], bool], wrong: Callable[[Exception], None], every: float = 0.7, moment: float = _A_MOMENT) -> None:
    seen, until = _stamp(source), time.monotonic() + _LONGEST
    while time.monotonic() < until:
        still = going_on()
        now = _stamp(source)
        if now and now != seen:
            time.sleep(every / 2)
            if _stamp(source) != now:
                continue
            try:
                changed(source)
            except Exception:
                time.sleep(moment)
                if _stamp(source) != now:  # Blender was still writing it
                    continue
                try:
                    changed(source)
                except Exception as error:
                    wrong(error)
            seen = now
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
        raise Trouble("blender_failed", detail=_why(done.stderr + done.stdout) or f"exit code {done.returncode}")


def _why(said: str) -> str:
    """The line that tells it, without Blender's clock in front and the folders of this computer."""
    lines = [line for line in said.splitlines() if "error" in line.lower() and "script failed" not in line]
    return re.sub(r"(?:[A-Za-z]:)?[\\/][^\"']*[\\/]", "", re.sub(r"^.*\|\s*ERROR\s+", "", lines[-1]))[:200] if lines else ""
