from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
from ctypes import wintypes


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_CREATE_SUSPENDED = 0x4
_EXTENDED_LIMIT_INFORMATION = 9
_KILL_ON_JOB_CLOSE = 0x2000

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_kernel32.SetInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
]
_kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_ntdll = ctypes.WinDLL("ntdll")
_ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]


class Job:
    """Windows ends every process in the job when the handle closes, even if Python crashes."""

    def __init__(self) -> None:
        self._handle = _kernel32.CreateJobObjectW(None, None)
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
        if not self._handle or not _kernel32.SetInformationJobObject(
            self._handle, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def adopt(self, process: subprocess.Popen) -> None:
        handle = int(process._handle)
        if not _kernel32.AssignProcessToJobObject(self._handle, handle):
            error = ctypes.WinError(ctypes.get_last_error())
            process.kill()
            raise error
        _ntdll.NtResumeProcess(handle)

    def kill(self) -> None:
        _kernel32.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        _kernel32.CloseHandle(self._handle)


def start(command: list[str], child_in: int, child_out: int) -> tuple[subprocess.Popen, Job]:
    handles, job = _inheritable(child_in, child_out), Job()
    try:
        process = subprocess.Popen(
            [command[0], f"--remote-debugging-io-pipes={handles[0]},{handles[1]}", *command[1:]],
            startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles}),
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW,
        )
        job.adopt(process)
    except BaseException:
        job.close()
        raise
    return process, job


def start_quiet(command: list[str]) -> tuple[subprocess.Popen, Job]:
    """For a browser that is spoken to through a port."""
    job = Job()
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW)
        job.adopt(process)
    except BaseException:
        job.close()
        raise
    return process, job


def _inheritable(*descriptors: int) -> list[int]:
    handles = [msvcrt.get_osfhandle(descriptor) for descriptor in descriptors]
    for handle in handles:
        os.set_handle_inheritable(handle, True)
    return handles
