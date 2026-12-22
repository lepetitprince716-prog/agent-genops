"""Some programs write their settings back from memory while they run, which drops what was added meanwhile."""
from __future__ import annotations

import logging
import threading

from ..hub import Trouble
from . import settings_file
from .programs import AiProgram

LONGEST = 3600


def is_open(program: AiProgram) -> bool:
    return bool(program.saves_over) and bool(_processes(program))


def see_through_restart(program: AiProgram, wanted: bool) -> None:
    """Waits until the program is closed and then makes sure that our entry is there, or gone, as the person chose."""
    if is_open(program):
        threading.Thread(target=_follow, args=(program, wanted), name="underlight connect", daemon=True).start()


def _follow(program: AiProgram, wanted: bool) -> None:
    import psutil

    _, left = psutil.wait_procs(_processes(program), timeout=LONGEST)
    if left:
        return
    try:
        if settings_file.connected(program) != wanted:
            (settings_file.connect if wanted else settings_file.disconnect)(program)
    except Trouble as trouble:
        logging.getLogger("underlight").warning("%s", trouble)


def _processes(program: AiProgram) -> list:
    import psutil

    found = []
    for process in psutil.process_iter(["name", "exe"]):
        # Claude Code and the desktop app are both called claude.exe; only the desktop app has a folder "resources" beside it.
        if (process.info["name"] or "").lower() in program.saves_over and _is_app(process.info["exe"]):
            found.append(process)
    return found


def _is_app(program: str | None) -> bool:
    from pathlib import Path

    return bool(program) and (Path(program).parent / "resources").is_dir()
