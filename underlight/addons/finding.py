from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..hub import places

EXTRAS = "extras"
"""Where the installer lays them, inside the pack. In the repository they lie beside it."""
_ID = re.compile(r"[a-z][a-z0-9_]{1,30}")


@dataclass(frozen=True)
class AddOn:
    """A folder with an `addon.json`. Nothing in it runs before the person switches it on."""

    id: str
    folder: Path
    about: dict[str, Any]

    def words(self, language: str) -> dict[str, str]:
        return _words(self.folder / "words" / f"{language}.json")


def found() -> dict[str, AddOn]:
    here: dict[str, AddOn] = {}
    for root in (places.PACK / EXTRAS, places.PACK.parent / "addons"):
        for path in sorted(root.glob("*/addon.json")):
            try:
                about = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            id = path.parent.name
            if about.get("for") == "underlight-sketchiii" and _ID.fullmatch(id):
                here.setdefault(id, AddOn(id, path.parent, about))
    return here


@lru_cache(maxsize=32)
def _words(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8"))
