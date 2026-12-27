"""Some programs write their settings back from memory while they run, which drops what was added meanwhile."""
from __future__ import annotations

import logging
import threading

from ..hub import Trouble
from . import settings_file
from .programs import AiProgram

LONGEST = 3600
_latest: dict[str, object] = {}
"""The latest choice for each program. Whoever still waits because of an earlier one leaves the file alone."""


def is_open(program: AiProgram) -> bool:
    return bool(program.saves_over) and bool(_processes(program))


def see_through_restart(program: AiProgram, wanted: bool) -> None:
    """Waits until the program is closed and then makes sure that our entry is there, or gone, as the person chose last."""
    choice = _latest[program.id] = object()
    if is_open(program):
        threading.Thread(target=_follow, args=(program, wanted, choice), name="underlight connect", daemon=True).start()


def _follow(program: AiProgram, wanted: bool, choice: object) -> None:
    import psutil

    _, left = psutil.wait_procs(_processes(program), timeout=LONGEST)
    if left or _latest[program.id] is not choice:
        return
    try:
        if settings_file.connected(program) != wanted:
            (settings_file.connect if wanted else settings_file.disconnect)(program)
    except Trouble as trouble:
        logging.getLogger("underlight").warning("%s", trouble)


def _processes(program: AiProgram) -> list:
    try:
        import psutil
    except ImportError:  # the installer may run this with a Python that never ran ComfyUI
        return []
    found = []
    for process in psutil.process_iter(["name", "exe"]):
        # Claude Code and the desktop app are both called claude.exe; only the desktop app has a folder "resources" beside it.
        if (process.info["name"] or "").lower() in program.saves_over and _is_app(process.info["exe"]):
            found.append(process)
    return found


def _is_app(program: str | None) -> bool:
    from pathlib import Path

    return bool(program) and (Path(program).parent / "resources").is_dir()
