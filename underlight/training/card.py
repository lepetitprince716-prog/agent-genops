from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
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

    def __init__(self, ours: Path) -> None:
        """`ours` is the folder all programs of the trainers live in."""
        self._counters = _Counters() if os.name == "nt" and not practising() else None
        self._ours = ours
        self._known = {pid for pid, share in self._shares().items() if share > 20}

    def newcomer(self) -> str:
        """The program's name, "?" when Windows does not tell it, or nothing."""
        for pid, share in self._shares().items():
            if share > 25 and pid > 4 and pid not in self._known:
                program = _program(pid)
                if program is None:
                    return "?"
                if program.stem.lower() not in _QUIET and not program.is_relative_to(self._ours):
                    return program.stem
        return ""

    def still_there(self, name: str) -> bool:
        return any(share > 10 and (program.stem if (program := _program(pid)) else "?") == name for pid, share in self._shares().items())

    def _shares(self) -> dict[int, float]:
        return self._counters.shares() if self._counters else {}


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _Value(ctypes.Structure):
        _fields_ = [("status", wintypes.DWORD), ("number", ctypes.c_double)]

    class _Item(ctypes.Structure):
        _fields_ = [("name", wintypes.LPWSTR), ("value", _Value)]

    _MORE_DATA = 0x800007D2
    _DOUBLE = 0x200

    class _Counters:
        """The figures Task Manager shows under GPU, by process. The first reading is always empty."""

        def __init__(self) -> None:
            self._pdh = ctypes.WinDLL("pdh")
            self._query, self._counter = wintypes.HANDLE(), wintypes.HANDLE()
            self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
            self._works = self._pdh.PdhAddEnglishCounterW(self._query, r"\GPU Engine(*)\Utilization Percentage", 0, ctypes.byref(self._counter)) == 0
            if self._works:
                self._pdh.PdhCollectQueryData(self._query)
                ctypes.windll.kernel32.Sleep(500)

        def shares(self) -> dict[int, float]:
            if not self._works or self._pdh.PdhCollectQueryData(self._query):
                return {}
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            ask = self._pdh.PdhGetFormattedCounterArrayW
            if ask(self._counter, _DOUBLE, ctypes.byref(size), ctypes.byref(count), None) & 0xFFFFFFFF != _MORE_DATA:
                return {}
            room = ctypes.create_string_buffer(size.value)
            items = ctypes.cast(room, ctypes.POINTER(_Item))
            if ask(self._counter, _DOUBLE, ctypes.byref(size), ctypes.byref(count), items):
                return {}
            shares: dict[int, float] = {}
            for item in items[: count.value]:
                pid, _, engine = item.name.removeprefix("pid_").partition("_")
                if item.value.status == 0 and pid.isdigit() and ("engtype_3D" in engine or "engtype_Compute" in engine or "engtype_Cuda" in engine):
                    shares[int(pid)] = max(shares.get(int(pid), 0), item.value.number)
            return shares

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
    _Counters = None

    def _program(pid: int) -> Path | None:
        return None
