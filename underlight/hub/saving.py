from __future__ import annotations

import itertools
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from .places import patiently

_NOT_IN_NAMES = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f-\x9f]+')
_UNSEEN = re.compile(r"[\xad\u061c\u200b\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\ud800-\udfff]+")
"""Halves of characters, and signs that only turn the letters after them round or show nothing at all."""
_LONGEST = 130
"""Bytes, because drives count them. An encrypted one takes 143, with the ending and a number."""
_KNOWN = {"Pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB", "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Downloads": "374DE290-123F-4565-9164-39C4925E467B", "Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7"}
_XDG = {"Downloads": "DOWNLOAD"}
_RESERVED = re.compile(r"(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9¹²³])$", re.IGNORECASE)


def name_from(idea: str) -> str:
    """A file name Windows accepts, from whatever the person said in whatever language."""
    line = _NOT_IN_NAMES.sub(" ", _UNSEEN.sub("", idea))
    name = shortened(" ".join(line.split()), 60).encode()[:_LONGEST].decode(errors="ignore").strip(" .")
    return f"{name} picture" if _RESERVED.match(name.split(".")[0].strip()) else name or "picture"


def shortened(words: str, most: int) -> str:
    """As much as fits, up to the end of a word or of a part of the sentence. Writing without spaces ends at a comma where one is near."""
    if len(words) <= most:
        return words
    ends = [found.start() for found in re.finditer(r"[\s,;，、；。]", words[: most + 1])]
    return words[: ends[-1]].rstrip(" ,;，、；。") if ends and ends[-1] > most // 2 else words[:most]


def pictures_folder() -> Path:
    return known_folder("Pictures")


def known_folder(name: str) -> Path:
    """One of the person's own folders, wherever they or OneDrive moved it, and however their Linux calls it."""
    if sys.platform == "win32":
        import ctypes
        import uuid

        found = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.create_string_buffer(uuid.UUID(_KNOWN[name]).bytes_le, 16), 0, None, ctypes.byref(found)) == 0:
            folder = Path(found.value or "")
            ctypes.windll.ole32.CoTaskMemFree(found)
            return folder
    elif sys.platform == "linux":
        try:
            said = (Path.home() / ".config" / "user-dirs.dirs").read_text(encoding="utf-8")
        except (OSError, ValueError):
            said = ""
        if moved := re.search(rf'^XDG_{_XDG.get(name, name.upper())}_DIR="\$HOME/([^"]+)"', said, re.M):
            return Path.home() / moved[1]
    return Path.home() / name


def show_marked(path: Path) -> bool:
    """Open the person's file manager with this one file or folder marked. False where no window can open."""
    if sys.platform == "win32":
        import ctypes

        session = ctypes.c_ulong()
        if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)) or not session.value:
            return False  # a service has no screen
        subprocess.Popen(f'explorer /select,"{path}"')
        return True
    if sys.platform == "darwin":
        return subprocess.run(["open", "-R", str(path)], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) or not shutil.which("xdg-open"):
        return False
    subprocess.Popen(["xdg-open", str(path.parent)], stdin=subprocess.DEVNULL, start_new_session=True)
    return True


def write_new(folder: Path, name: str, ending: str, body: bytes) -> Path:
    """Write a file that was not there before, whole or not at all. A name that is taken gets a number."""
    draft = folder / f".{secrets.token_hex(6)}.new"
    file = draft.open("xb")
    try:
        with file:
            file.write(body)
            file.flush()
            os.fsync(file.fileno())
        for number in itertools.count(1):
            target = folder / f"{name}{f' {number}' if number > 1 else ''}{ending}"
            try:
                patiently(lambda: _named(draft, target))
                return target
            except FileExistsError:
                continue
    finally:
        patiently(lambda: draft.unlink(missing_ok=True))


def _named(draft: Path, target: Path) -> None:
    """Only Windows refuses to move a file onto another one. Elsewhere it gets a second name, and on a drive without second names the name is taken first."""
    if sys.platform == "win32":
        return os.rename(draft, target)
    try:
        os.link(draft, target)
    except FileExistsError:
        raise
    except OSError:
        target.open("xb").close()
        try:
            os.replace(draft, target)
        except OSError:
            target.unlink()
            raise
