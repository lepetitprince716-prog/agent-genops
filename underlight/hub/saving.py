from __future__ import annotations

import re
import sys
from pathlib import Path

_NOT_IN_NAMES = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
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
    """The person's own Pictures folder, wherever they or OneDrive moved it."""
    if sys.platform == "win32":
        import ctypes
        import uuid

        found = ctypes.c_wchar_p()
        pictures_id = uuid.UUID("33E28130-4E1E-4676-835A-98395C3BC3BB").bytes_le
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.create_string_buffer(pictures_id, 16), 0, None, ctypes.byref(found)) == 0:
            folder = Path(found.value or "")
            ctypes.windll.ole32.CoTaskMemFree(found)
            return folder
    return Path.home() / "Pictures"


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
