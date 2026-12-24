from __future__ import annotations

import re
import sys
from pathlib import Path

_NOT_IN_NAMES = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_KNOWN = {"Pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB", "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Downloads": "374DE290-123F-4565-9164-39C4925E467B", "Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7"}
_XDG = {"Downloads": "DOWNLOAD"}
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)$", re.IGNORECASE)


def name_from(idea: str) -> str:
    """A file name Windows accepts, from whatever the person said in whatever language."""
    line = _NOT_IN_NAMES.sub(" ", idea)
    name = shortened(" ".join(line.split()), 60).strip(" .")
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


def write_new(folder: Path, name: str, ending: str, body: bytes) -> Path:
    """Write a file that was not there before. A name that is taken gets a number."""
    number = 1
    while True:
        target = folder / f"{name}{f' {number}' if number > 1 else ''}{ending}"
        try:
            with target.open("xb") as file:
                file.write(body)
            return target
        except FileExistsError:
            number += 1
