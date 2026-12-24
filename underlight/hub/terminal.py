"""Which terminal this program was started from. Only PowerShell needs to be told: it takes a line that begins with a quote for a text."""
from __future__ import annotations

import ctypes
import os
import sys
from functools import lru_cache

_POWERSHELL = ("powershell.exe", "pwsh.exe")
_TERMINALS = (*_POWERSHELL, "cmd.exe", "bash.exe", "sh.exe", "zsh.exe")


@lru_cache(1)
def is_powershell() -> bool:
    if sys.platform != "win32":
        return False
    running = _running()
    pid = os.getpid()
    for _ in range(4):  # a Python of an environment starts the real one
        pid = running.get(pid, (0, ""))[0]
        if (name := running.get(pid, (0, ""))[1]) in _TERMINALS:
            return name in _POWERSHELL
    return False


def _running() -> dict[int, tuple[int, str]]:
    """Every process with its parent and its name."""
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
            ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD), ("exe", ctypes.c_wchar * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        return {}
    found, entry = {}, Entry(size=ctypes.sizeof(Entry))
    try:
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.pid] = entry.parent, entry.exe.lower()
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return found
