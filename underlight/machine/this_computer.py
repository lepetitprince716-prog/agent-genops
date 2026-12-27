from __future__ import annotations

import json
import os
import shutil
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from .comfy import find_comfy
from .graphics import graphics
from .host import this_host
from .installed import programs
from .known import Known
from .model import Unknown
from .survey import redactor

_lock = threading.Lock()
_kept: dict[str, tuple[float, Any]] = {}


class Says(Protocol):
    """Whoever has the words of `texts/` in the reader's language, such as a `Call` of the hub. Nothing here needs more of the hub."""

    def say(self, key: str, **facts: object) -> str: ...


@dataclass(frozen=True)
class Computer:
    """What decides whether a model fits. `None` means the computer would not say, and a card of 0 GB that there is none with memory of its own."""

    card: str = ""
    card_gb: int | None = None
    memory_gb: int | None = None


def computer() -> Computer:
    if pretended := _pretended():
        return Computer(pretended.get("card", "pretended card"), pretended.get("card_gb"), pretended.get("memory_gb"))
    return _once("computer", 24 * 3600, _read, keep=lambda found: found.card_gb is not None and found.memory_gb is not None)


def card_gb(call: Says) -> int:
    """The largest card's memory as it stands on the box, 0 when it could not be read."""
    return computer().card_gb or 0


def summary(call: Says) -> str:
    """The computer in one sentence, for the page and the AI. Read once, then kept."""
    found = computer()
    known = "nothing" if not found.memory_gb else "both" if found.card_gb else "memory" if found.card_gb is None else "no_card"
    return call.say(f"machine.summary.{known}", card=found.card or "GPU", card_gb=found.card_gb, memory_gb=found.memory_gb)


def model_folders() -> list[Path]:
    """Where every ComfyUI on this computer keeps its models. Takes seconds the first time; real paths, not for showing."""
    if (pretended := _pretended()) and "model_folders" in pretended:
        return [Path(folder) for folder in pretended["model_folders"]]
    return _other_comfyuis()


def downloads_folder() -> Path | None:
    if (pretended := _pretended()) and "model_folders" in pretended:
        return None
    return this_host().folders.downloads


def free_bytes(folder: Path) -> int:
    pretended = _pretended().get("free_gb")
    return shutil.disk_usage(folder).free if pretended is None else int(pretended * 10**9)


def shown(path: str | os.PathLike[str]) -> str:
    """A path as an AI or a forum may read it: without the person's name."""
    return _redactor().text(str(path))


@lru_cache(maxsize=None)
def _redactor():
    return redactor()


def _pretended() -> dict[str, Any]:
    return json.loads(os.environ.get("UNDERLIGHT_PRETEND") or "{}") if os.environ.get("UNDERLIGHT_DEV") or os.environ.get("UNDERLIGHT_TESTS") else {}


def _once(name: str, seconds: float, ask, keep=lambda found: True) -> Any:
    with _lock:
        until, found = _kept.get(name, (0.0, None))
        if time.monotonic() >= until:
            found = ask()
            # what could not be read is asked again soon, and not at every call
            _kept[name] = time.monotonic() + (seconds if keep(found) else 60), found
        return found


def _read() -> Computer:
    host = this_host()
    try:
        memory = max(1, round(host.memory().ram_total / 1024**3))
    except Exception:
        memory = None
    try:
        seen = graphics(host)
    except Exception:
        seen = Unknown("the card could not be read")
    cards = () if isinstance(seen, Unknown) else seen.gpus
    # an NVIDIA card is the one that draws, also when it would not say how large it is
    cards = [gpu for gpu in cards if gpu.vendor == "nvidia"] or cards
    best = max((gpu for gpu in cards if isinstance(gpu.vram_total_mb, int)), key=lambda gpu: gpu.vram_total_mb, default=None)
    if best:
        return Computer(best.name, round(best.vram_total_mb / 1024), memory)
    none = not isinstance(seen, Unknown) and not seen.gpus and not seen.problems
    return Computer(card_gb=0 if none else None, memory_gb=memory)


def _folders() -> list[Path]:
    host = this_host()
    try:
        listed = programs(host)
    except Exception:
        listed = []
    try:
        found = find_comfy(host, listed, time.monotonic() + 12)
    except Exception:
        return []
    return [Path(folder) for install in found.installs for folder in install.model_folders]


_other_comfyuis = Known(_folders, 600)
