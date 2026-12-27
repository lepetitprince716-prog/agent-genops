"""A Windows shortcut, written by Windows itself. Scripting hosts lose the letters that the system's old code page lacks."""
from __future__ import annotations

import ctypes
from ctypes import POINTER, byref, c_int, c_void_p, c_wchar_p
from pathlib import Path

_SHELL_LINK, _SHELL_LINK_W, _PERSIST_FILE = (
    "{00021401-0000-0000-C000-000000000046}", "{000214F9-0000-0000-C000-000000000046}", "{0000010B-0000-0000-C000-000000000046}",
)
# places of the methods in the tables of IUnknown, IShellLinkW and IPersistFile
_ASK, _RELEASE, _DESCRIPTION, _FOLDER, _ICON, _PATH, _SAVE = 0, 2, 7, 9, 17, 20, 6


def write(link: Path, target: Path, about: str, icon: Path) -> None:
    ole = ctypes.OleDLL("ole32")
    ole.CoInitialize(None)
    shell, file = c_void_p(), c_void_p()
    try:
        ole.CoCreateInstance(_id(_SHELL_LINK), None, 1, _id(_SHELL_LINK_W), byref(shell))
        _do(shell, _PATH, (c_wchar_p, str(target)))
        _do(shell, _FOLDER, (c_wchar_p, str(target.parent)))
        _do(shell, _DESCRIPTION, (c_wchar_p, about))
        _do(shell, _ICON, (c_wchar_p, str(icon)), (c_int, 0))
        _do(shell, _ASK, (c_void_p, _id(_PERSIST_FILE)), (POINTER(c_void_p), byref(file)))
        _do(file, _SAVE, (c_wchar_p, str(link)), (c_int, 1))
    finally:
        for held in (file, shell):
            if held:
                _do(held, _RELEASE)
        ole.CoUninitialize()


def _do(held: c_void_p, place: int, *given: tuple) -> None:
    table = ctypes.cast(held, POINTER(POINTER(c_void_p))).contents
    result = ctypes.c_ulong if place == _RELEASE else ctypes.HRESULT
    ctypes.WINFUNCTYPE(result, c_void_p, *(kind for kind, _ in given))(table[place])(held, *(value for _, value in given))


def _id(text: str) -> ctypes.Array:
    held = (ctypes.c_byte * 16)()
    ctypes.OleDLL("ole32").CLSIDFromString(c_wchar_p(text), byref(held))
    return held
