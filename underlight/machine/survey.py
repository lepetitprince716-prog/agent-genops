from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .clients import ai_clients
from .comfy import find_comfy
from .graphics import graphics
from .hardware import disks, memory, system
from .host import Host, this_host
from .installed import Program, programs
from .model import Machine, Unknown
from .privacy import Redactor
from .troubles import troubles


class _Probe:
    """One question asked on its own thread; whatever goes wrong becomes an Unknown."""

    def __init__(self, what: str, ask: Callable[[], Any]) -> None:
        self.what = what
        self.answer: Any = None

        def run() -> None:
            try:
                self.answer = ask()
            except Exception as error:
                reason = getattr(error, "strerror", None) or type(error).__name__
                self.answer = Unknown(f"{what} could not be read: {reason}")

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def result(self, deadline: float) -> Any:
        self.thread.join(max(deadline - time.monotonic(), 0))
        if self.thread.is_alive():
            return Unknown(f"reading {self.what} did not finish in time")
        return self.answer


def _short_name(path: Path) -> Path | None:
    if os.name != "nt":
        return None
    import ctypes

    buffer = ctypes.create_unicode_buffer(600)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, 600):
        return None
    return Path(buffer.value)


def _redactor(host: Host) -> Redactor:
    home = host.folders.home
    homes = [home]
    for other in (lambda: Path(os.path.realpath(home)), lambda: _short_name(home)):
        try:
            path = other()
        except OSError:
            continue
        if path and path not in homes:
            homes.append(path)
    try:
        user, computer = host.identity()
    except Exception:
        user, computer = "", ""
    return Redactor(homes, user, computer)


def redactor() -> Redactor:
    """Takes this person's names, folders and addresses out of a text."""
    return _redactor(this_host())


def look(
    target: str | os.PathLike[str] | None = None,
    min_free_gb: float = 40,
    *,
    host: Host | None = None,
    seconds: float = 9.0,
) -> Machine:
    """What this computer can do and what is already on it.

    `target` is a folder something is about to be installed into; it is checked for path trouble and free space.
    Paths under the user folder are written with `~`.
    """
    started = time.monotonic()
    host = host or this_host()
    deadline = started + seconds
    target_path = Path(os.path.abspath(os.path.expanduser(target))) if target is not None else None

    listed = _Probe("the list of installed programs", lambda: programs(host))

    def registered() -> list[Program]:
        found = listed.result(started + seconds / 3)
        return [] if isinstance(found, Unknown) else found

    card = _Probe("the graphics cards", lambda: graphics(host, timeout=min(5.0, seconds * 0.6)))
    mem = _Probe("memory", lambda: memory(host))
    drives = _Probe("the drives", lambda: disks(host))
    windows = _Probe("the system version", lambda: system(host))
    apps = _Probe("the AI clients", lambda: ai_clients(host, registered()))
    comfy = _Probe("ComfyUI installs", lambda: find_comfy(host, registered(), started + seconds * 0.85))

    graphics_result = card.result(deadline)
    disk_result = drives.result(deadline)
    system_result = windows.result(deadline)
    comfy_result = comfy.result(deadline)
    folders = [] if isinstance(comfy_result, Unknown) else [Path(i.folder) for i in comfy_result.installs]
    trouble = _Probe(
        "possible problems",
        lambda: troubles(host, target_path, folders, disk_result, system_result, min_free_gb),
    )
    machine = Machine(
        graphics=graphics_result,
        memory=mem.result(deadline),
        disks=disk_result,
        system=system_result,
        troubles=trouble.result(max(deadline, time.monotonic() + 0.5)),
        comfyui=comfy_result,
        ai_clients=apps.result(deadline),
        seconds=round(time.monotonic() - started, 2),
    )
    return _redactor(host).clean(machine)
