from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .files import Lock, is_held

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Programs that draw a window all day and are neither a game nor somebody at work on a picture.
_QUIET = {"dwm", "explorer", "chrome", "msedge", "msedgewebview2", "firefox", "brave", "opera", "searchhost", "startmenuexperiencehost",
          "shellexperiencehost", "textinputhost", "lockapp", "widgets", "csrss", "system", "claude", "codex", "code", "cursor", "discord",
          "slack", "steamwebhelper", "steam", "nvcontainer", "nvidia overlay", "nvidia share", "obs64", "wallpaper32", "wallpaper64"}


@dataclass(frozen=True)
class Memory:
    total: int
    free: int


def practising() -> bool:
    return bool(os.environ.get("UNDERLIGHT_PRACTICE"))


def memory() -> Memory | None:
    """Megabytes of the first NVIDIA card, None without one. In practice there is always one of 16 GB."""
    if practising():
        return Memory(16384, 15000)
    try:
        ran = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW)
        total, free = ran.stdout.splitlines()[0].split(",")
        return Memory(int(total), int(free))
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def lock(data: Path) -> Lock:
    return Lock(_lock_path(data))


def is_taken(data: Path) -> bool:
    return is_held(_lock_path(data))


def _lock_path(data: Path) -> Path:
    """One for the whole computer, because two ComfyUI folders may share one card."""
    return data / "training" / "card.lock" if practising() else Path(tempfile.gettempdir()) / "underlight-card.lock"


class Watch:
    """Sees a program begin to work the card hard. What was already busy when the watch began does not count."""

    def __init__(self, ours: Callable[[], set[int]] = set) -> None:
        """`ours` tells the numbers of the trainer's own processes: its Python may begin another one that lies anywhere."""
        self._ours = ours
        self._known = {pid for pid, share in self._shares().items() if share > 20}

    def newcomer(self) -> str:
        """The program's name, "?" when Windows does not tell it, or nothing."""
        for pid, share in self._shares().items():
            if share > 25 and pid > 4 and pid not in self._known:
                program = _program(pid)
                if (program is None or program.stem.lower() not in _QUIET) and pid not in self._ours():
                    return program.stem if program else "?"
        return ""

    def still_there(self, name: str) -> bool:
        return any(share > 10 and (program.stem if (program := _program(pid)) else "?") == name for pid, share in self._shares().items())

    def _shares(self) -> dict[int, float]:
        shares: dict[int, float] = {}
        for pid, engine, share in _read(r"\GPU Engine(*)\Utilization Percentage"):
            if "engtype_3D" in engine or "engtype_Compute" in engine or "engtype_Cuda" in engine:
                shares[pid] = max(shares.get(pid, 0), share)
        return shares


@dataclass(frozen=True)
class Held:
    """Megabytes. `spilled` is what Windows put into main memory because the card was full: the driver does not fail then, it becomes ten times slower."""

    on_card: int = 0
    spilled: int = 0


def held(pids: set[int]) -> Held:
    if os.name != "nt" or practising():
        return Held(sum(size for pid, _, size in _others() if pid in pids))
    on_card, spilled = (round(sum(size for pid, _, size in _read(rf"\GPU Process Memory(*)\{kind} Usage") if pid in pids) / 2**20) for kind in ("Dedicated", "Shared"))
    return Held(min(on_card, now.total - now.free) if (now := memory()) else on_card, spilled)


def biggest_guest() -> tuple[str, int]:
    """Before we begin: how many megabytes others hold, and which of them most likely the most."""
    if practising():
        return os.environ.get("UNDERLIGHT_PRACTICE_GUEST", ""), 9000 if os.environ.get("UNDERLIGHT_PRACTICE_GUEST") else 0
    now = memory()
    if now is None:
        return "", 0
    used, sizes = now.total - now.free, {}
    for pid, _, size in _read(r"\GPU Process Memory(*)\Dedicated Usage") if os.name == "nt" else _others():
        sizes[pid] = sizes.get(pid, 0) + (size / 2**20 if os.name == "nt" else size)
    # For programs that draw windows Windows sometimes counts more than the card has.
    likely = sorted((pid for pid in sizes if sizes[pid] <= used), key=lambda pid: -sizes[pid])
    return next((program.stem for pid in likely if (program := _program(pid))), "?"), used


def _others() -> list[tuple[int, str, float]]:
    """What the driver tells of programs that calculate on the card. On Windows it tells no sizes."""
    if practising():
        return []
    try:
        ran = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW)
        return [(int(pid), "", float(size)) for pid, size in (line.split(",") for line in ran.stdout.splitlines() if line.count(",") == 1) if size.strip().isdigit()]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def _read(path: str) -> list[tuple[int, str, float]]:
    """The process, the rest of the name and the figure, for each line of a counter of Windows."""
    return _counter(path).read() if os.name == "nt" and not practising() else []


@lru_cache(maxsize=None)
def _counter(path: str) -> _Counter:
    return _Counter(path)


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _Value(ctypes.Structure):
        _fields_ = [("status", wintypes.DWORD), ("number", ctypes.c_double)]

    class _Item(ctypes.Structure):
        _fields_ = [("name", wintypes.LPWSTR), ("value", _Value)]

    _MORE_DATA = 0x800007D2
    _DOUBLE = 0x200

    class _Counter:
        """Figures Task Manager shows under GPU, by process. The first reading is always empty."""

        def __init__(self, path: str) -> None:
            self._pdh = ctypes.WinDLL("pdh")
            self._query, self._counter = wintypes.HANDLE(), wintypes.HANDLE()
            self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
            self._works = self._pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(self._counter)) == 0
            if self._works:
                self._pdh.PdhCollectQueryData(self._query)
                ctypes.windll.kernel32.Sleep(500)

        def read(self) -> list[tuple[int, str, float]]:
            if not self._works or self._pdh.PdhCollectQueryData(self._query):
                return []
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            ask = self._pdh.PdhGetFormattedCounterArrayW
            if ask(self._counter, _DOUBLE, ctypes.byref(size), ctypes.byref(count), None) & 0xFFFFFFFF != _MORE_DATA:
                return []
            room = ctypes.create_string_buffer(size.value)
            items = ctypes.cast(room, ctypes.POINTER(_Item))
            if ask(self._counter, _DOUBLE, ctypes.byref(size), ctypes.byref(count), items):
                return []
            named = ((item.name.removeprefix("pid_").partition("_"), item.value) for item in items[: count.value])
            return [(int(pid), rest, value.number) for (pid, _, rest), value in named if value.status == 0 and pid.isdigit()]

    def in_job(handle: int) -> set[int]:
        """The processes of a job: the trainer and whatever it began."""
        class List(ctypes.Structure):
            _fields_ = [("assigned", wintypes.DWORD), ("count", wintypes.DWORD), ("pids", ctypes.c_size_t * 256)]

        found = List()
        ctypes.windll.kernel32.QueryInformationJobObject(wintypes.HANDLE(handle), 3, ctypes.byref(found), ctypes.sizeof(found), None)
        return set(found.pids[: found.count])

    def _program(pid: int) -> Path | None:
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            return Path(path.value) if kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, path, ctypes.byref(size)) else None
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
else:
    def _program(pid: int) -> Path | None:
        try:
            return Path(os.readlink(f"/proc/{pid}/exe"))
        except OSError:
            return None
