"""How a press on the page gets into a chat that does not listen: a message to a conversation we know, or a link that opens the program with one line written.

Both are templates in `programs.json`. `{line}` is a text of ours and `{thread}` a name of a conversation; nothing else is ever put in, and no shell reads them."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from ..hub import Call, events, guests, places
from ..machine import Known
from . import settings_file
from .programs import AiProgram, all_programs

log = logging.getLogger("underlight")
_THREAD = re.compile(r"[\w-]{8,80}")
_ACTED_ON = re.compile(r"""[\x00-\x1f"&|<>^%!`$\\]""")
_KEPT = 60
_PATIENCE = 8
_UNSEEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_settings: dict[str, tuple[tuple[int, int], bool]] = {}
"""Whether a program's settings lead to us, for as long as its file is not written again. The page asks often, and some of these files are large."""

programs_here = Known(lambda: [program for program in all_programs() if program.here], 60)


@dataclass(frozen=True)
class Way:
    program: AiProgram
    thread: str = ""
    beside: bool = False

    @property
    def sends(self) -> tuple[str, ...]:
        """The command that puts a line into a chat by itself, when this program can and the chat is known."""
        its = self.program.sends
        return its if its and (self.thread or "{thread}" not in its) and _new_enough(its[0], self.program.sends_since) else ()

    @property
    def links(self) -> tuple[str, ...]:
        return self.program.opens_beside if self.beside and self.program.opens_beside else self.program.opens


def near(call: Call, sheet: str = "", beside: str = "") -> Way | None:
    """The program a press goes to when no chat listens: the one whose window shows the page, the one that worked on this sheet, the last one that called, any that is connected."""
    here = programs_here()
    connected = [program for program in here if _connected(program)]
    threads, last = _threads(call), guests.last(call)
    known = threads["sheets"].get(sheet, "")
    wanted = [
        *(program for program in connected if beside and program.beside == beside), *(program for program in here if known and known.startswith(f"{program.id} ")),
        *(program for program in connected if last and last in (program.called, program.name)), *connected, *(program for program in here if threads["last"].startswith(f"{program.id} ")),
    ]
    if not wanted:
        return None
    thread = next((one.partition(" ")[2] for one in (known, threads["last"]) if one.startswith(f"{wanted[0].id} ")), "")
    return Way(wanted[0], thread, bool(beside) and wanted[0].beside == beside)


def _connected(program: AiProgram) -> bool:
    try:
        file = program.file.stat()
    except OSError:
        return settings_file.connected(program)
    now = file.st_mtime_ns, file.st_size
    before = _settings.get(program.id)
    if before is None or before[0] != now:
        before = _settings[program.id] = now, settings_file.connected(program)
    return before[1]


def remember(call: Call, sheet: str) -> None:
    """The conversation behind this call, and the sheet it works on. It stays on this computer."""
    if not call.thread or not _THREAD.fullmatch(call.thread.partition(" ")[2]):
        return
    known = _threads(call)
    sheets = {**{name: its for name, its in known["sheets"].items() if name != sheet}, **({sheet: call.thread} if sheet else {})}
    now = {"last": call.thread, "sheets": dict([*sheets.items()][-_KEPT:])}
    if now != known:
        _write(call, now)


def go(call: Call, way: Way, line: str) -> dict[str, bool]:
    """Send the line, or open the program with it. Neither: the page copies it."""
    if _ACTED_ON.search(line):
        raise ValueError("this line is not one of ours")
    if way.sends and _send(call, way, line):
        return {"sent": True}
    return {"opened": any(_open(link.replace("{line}", quote(line, safe=""))) for link in way.links)}


@lru_cache(maxsize=8)
def _new_enough(command: str, since: str) -> bool:
    program = shutil.which(command)
    if program is None or not since:
        return program is not None
    try:
        said = subprocess.run([program, "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=_PATIENCE, creationflags=_UNSEEN).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return False
    known = re.search(r"\d+\.\d+\.\d+", said)
    return bool(known) and [*map(int, known[0].split("."))] >= [*map(int, since.split("."))]


def _send(call: Call, way: Way, line: str) -> bool:
    words = [{"{line}": line, "{thread}": way.thread}.get(word, word) for word in way.sends]
    program = shutil.which(words[0])
    if program is None:
        return False
    try:
        done = subprocess.run([program, *words[1:]], stdin=subprocess.DEVNULL, capture_output=True, timeout=_PATIENCE, cwd=Path.home(), creationflags=_UNSEEN)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("%s did not take a message: %s", way.program.name, type(error).__name__)
        return False
    if done.returncode:
        log.warning("%s refused a message (%s)", way.program.name, done.returncode)
        if way.thread:
            _forget(call, f"{way.program.id} {way.thread}")
    return not done.returncode


def _open(link: str) -> bool:
    try:
        if sys.platform == "win32":
            os.startfile(link)
            return True
        return subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", link], stdin=subprocess.DEVNULL, capture_output=True, timeout=_PATIENCE).returncode == 0
    except (OSError, subprocess.SubprocessError) as error:
        log.info("no program opens this link: %s", type(error).__name__)
        return False


def _forget(call: Call, thread: str) -> None:
    known = _threads(call)
    _write(call, {"last": "" if known["last"] == thread else known["last"], "sheets": {sheet: its for sheet, its in known["sheets"].items() if its != thread}})
    events.tell("at_work", **guests.told(call))


def _threads(call: Call) -> dict:
    try:
        known = places.read(_file(call))
        return {"last": str(known["last"]), "sheets": dict(known["sheets"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"last": "", "sheets": {}}


def _write(call: Call, known: dict) -> None:
    places.write(_file(call), json.dumps(known))


def _file(call: Call) -> Path:
    return call.places.data / "threads.json"
