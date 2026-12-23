from __future__ import annotations

import os
import time

_STILL_ACTIVE = 259
_SINCE_1601 = 11644473600


def process_began(pid: int) -> float | None:
    """When a process began, or None once it is gone."""
    if pid <= 0:
        return None
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            if not os.path.isdir("/proc/self"):
                return 0.0
            with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as stat, open("/proc/uptime", encoding="utf-8") as uptime:
                age = _age(stat.read(), float(uptime.read().split()[0]), os.sysconf("SC_CLK_TCK"))
        except OSError:
            return None
        return None if age is None else time.time() - age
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


def work_of(pid: int) -> float | None:
    """A number that grows while a process or one it started calculates, reads or writes. None when it cannot be told."""
    try:
        import psutil

        first = psutil.Process(pid)
        whole = [first, *first.children(recursive=True)]
    except Exception:
        return None
    done = 0.0
    for one in whole:
        try:
            times = one.cpu_times()
            done += times.user + times.system
            moved = one.io_counters()
            done += moved.read_bytes + moved.write_bytes
        except (psutil.Error, AttributeError, OSError):
            if one is first and not done:
                return None
    return done


def _age(stat: str, uptime: float, ticks: int) -> float | None:
    """Seconds since a process began, from its line in /proc. None when it has ended and only its parent has not noticed."""
    # The date of the folder /proc/<pid> is when somebody first looked, not when the process began.
    state, *numbers = stat.rpartition(")")[2].split()
    return None if state in "ZX" else uptime - int(numbers[18]) / ticks
