"""Starts ComfyUI again the way it was started, once this one is gone. Only for a ComfyUI that we started."""
from __future__ import annotations

import _thread
import json
import os
import subprocess
import sys
import threading
import time

from ..hub import Trouble, places

STARTED_BY_US = "UNDERLIGHT_STARTED"
_AFTER = """
import json, os, subprocess, sys, time
pid, command, folder = int(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
if os.name == "nt":
    import _winapi
    try:
        _winapi.WaitForSingleObject(_winapi.OpenProcess(0x00100000, False, pid), 60000)
    except OSError:
        pass
else:
    for _ in range(600):
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.1)
subprocess.Popen(command, cwd=folder, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
"""


def ours() -> bool:
    return bool(os.environ.get(STARTED_BY_US))


def restart() -> None:
    last = places.last_start()
    if last is None or last.pid != os.getpid():
        raise Trouble("cannot_restart")
    quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([sys.executable, "-c", _AFTER, str(os.getpid()), json.dumps([last.python, *last.arguments]), last.folder], creationflags=quiet, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=_leave, name="underlight restart", daemon=True).start()


def _leave() -> None:
    time.sleep(1)
    _thread.interrupt_main()
    time.sleep(8)
    os._exit(0)
