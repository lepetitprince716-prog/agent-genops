from __future__ import annotations

import json
import subprocess
import time
import webbrowser
from typing import Annotated

from . import places
from .call import Answer, Call, Next
from .comfy import Comfy
from .operations import operation
from .troubles import Repair, Trouble

_PATIENCE = 40
_STARTED = places.PACK / ".state" / "starting.json"


@operation(offline=True)
def open_desk(call: Call, sheet: Annotated[str, "Open this sheet. Leave empty for the one last worked on."] = "") -> Answer:
    """Open the desk in the person's browser. Starts ComfyUI first if it is closed."""
    comfy = call.comfy or _start()
    if comfy is None:
        return Answer({"starting": True}, Next("open_desk", {"sheet": sheet} if sheet else {}, call.say("hub.next.still_starting")))
    address = f"{comfy.url}/underlight/" + (f"#{sheet}" if sheet else "")
    webbrowser.open(address)
    return Answer({"address": address}, None if sheet else Next("list_cards", {}, call.say("hub.next.cards")))


def _start() -> Comfy | None:
    """The ComfyUI of last time, started again. None when it needs longer than one call may last: the next call goes on waiting for the same one."""
    last = places.last_start()
    if last is None:
        raise Trouble("never_started")
    comfy, until = Comfy(last.url), time.monotonic() + _PATIENCE
    pid = _already_starting() or _launch(last)
    while time.monotonic() < until:
        if comfy.has_underlight():
            return comfy
        if not _is_alive(pid):
            raise Trouble("comfy_did_not_start", Repair("check_computer"), Repair("open_desk"), folder=last.folder)
        time.sleep(0.5)
    return None


def _launch(last: places.LastStart) -> int:
    window = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    # Some chat programs end everything they started when they close. ComfyUI is meant to stay.
    apart = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    command = [last.python, *last.arguments]
    try:
        process = subprocess.Popen(command, cwd=last.folder, creationflags=window | apart)
    except PermissionError:
        process = subprocess.Popen(command, cwd=last.folder, creationflags=window)
    except OSError:
        raise Trouble("comfy_did_not_start", Repair("check_computer"), Repair("open_desk"), folder=last.folder) from None
    places.write(_STARTED, json.dumps({"pid": process.pid, "at": time.time()}))
    return process.pid


def _already_starting() -> int:
    try:
        started = places.read(_STARTED)
    except (OSError, ValueError):
        return 0
    return started["pid"] if time.time() - started["at"] < 900 and _is_alive(started["pid"]) else 0


def _is_alive(pid: int) -> bool:
    import psutil

    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False
