from __future__ import annotations

import json
import locale
import sys

from ..hub import places, texts


def persons() -> str:
    """The language chosen on the desk, else the first one in the person's Windows language list."""
    last = places.last_start()
    here = last.places if last else places.guessed()
    try:
        chosen = json.loads((here.data / "settings.json").read_text(encoding="utf-8")).get("desk", {}).get("language")
    except (OSError, ValueError):
        chosen = None
    return texts.nearest(chosen or _first_of_windows() or (locale.getlocale()[0] or "en"))


def _first_of_windows() -> str:
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\International\User Profile") as key:
            return winreg.QueryValueEx(key, "Languages")[0][0]
    except (OSError, IndexError):
        return ""
