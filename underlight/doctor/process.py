from __future__ import annotations

import os

_STILL_ACTIVE = 259
_SINCE_1601 = 11644473600


def process_began(pid: int) -> float | None:
    """When a process began, or None once it is gone."""
    if pid <= 0:
        return None
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return os.stat(f"/proc/{pid}").st_mtime if os.path.isdir(f"/proc/{pid}") else 0.0
        except OSError:
            return None
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = wintypes.HANDLE(kernel.OpenProcess(0x1000, False, pid))
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        times = [wintypes.FILETIME() for _ in range(4)]
        kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        if code.value != _STILL_ACTIVE or not kernel.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return None
        return ((times[0].dwHighDateTime << 32) + times[0].dwLowDateTime) / 1e7 - _SINCE_1601
    finally:
        kernel.CloseHandle(handle)
