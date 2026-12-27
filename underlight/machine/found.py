"""Real paths, for the parts that write there. `look` is for reading and showing: it hides the person's name."""
from __future__ import annotations

import time
from pathlib import Path

from .clients import ai_clients
from .comfy import classify, find_comfy
from .host import Host, this_host
from .installed import Program, programs
from .model import Client, ComfyInstall


def ai_programs(host: Host | None = None) -> tuple[Client, ...]:
    host = host or this_host()
    return ai_clients(host, _registered(host))


def comfy_installs(host: Host | None = None, seconds: float = 12) -> tuple[ComfyInstall, ...]:
    host = host or this_host()
    return find_comfy(host, _registered(host), time.monotonic() + seconds).installs


def _registered(host: Host) -> list[Program]:
    try:
        return programs(host)
    except OSError:
        return []


def comfyui_at(folder: Path) -> tuple[Path, Path] | None:
    """(the folder that holds everything, the folder with main.py) for a ComfyUI, or for the folder that holds one."""
    match = classify(folder)
    return match[:2] if match else None
