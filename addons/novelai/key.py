"""The person's key. Windows locks it so that only this person on this computer can open it. Where there is no such lock it is never
written down, and forgotten when ComfyUI closes. Nothing here says the key in a text, a trouble or a log."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from ...hub import Call
from ...hub.places import patiently
from .. import outside

CAN_LOCK = sys.platform == "win32"
_FOR = b"underlight outside key"
_held: dict[Path, str] = {}


def keep(call: Call, key: str) -> None:
    path = _path(call)
    if not CAN_LOCK:
        _held[path] = key
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".new")
    draft.write_bytes(_windows("CryptProtectData", key.encode("utf-8")))
    patiently(lambda: os.replace(draft, path))


def read(call: Call) -> str:
    """Empty when there is none, or when it was locked by somebody else, on another computer or before Windows was installed anew."""
    path = _path(call)
    if not CAN_LOCK:
        return _held.get(path, "")
    try:
        return _windows("CryptUnprotectData", path.read_bytes()).decode("utf-8")
    except (OSError, ValueError):
        return ""


def forget(call: Call) -> None:
    _held.pop(_path(call), None)
    outside.forget(call, "novelai")


def _path(call: Call) -> Path:
    return outside.place(call, "novelai") / "key.locked"


def _windows(function: str, given: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    def blob(content: bytes) -> Blob:
        return Blob(len(content), ctypes.cast(ctypes.create_string_buffer(content, len(content)), ctypes.POINTER(ctypes.c_char)))

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    free = ctypes.WinDLL("kernel32", use_last_error=True).LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    act = getattr(crypt, function)
    act.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    act.restype = wintypes.BOOL
    came, no_window = Blob(), 0x1
    inside, entropy = blob(given), blob(_FOR)
    if not act(ctypes.byref(inside), None, ctypes.byref(entropy), None, None, no_window, ctypes.byref(came)):
        raise OSError(ctypes.get_last_error(), function)
    try:
        return ctypes.string_at(came.data, came.size)
    finally:
        free(ctypes.cast(came.data, ctypes.c_void_p))
