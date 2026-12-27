from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..hub import places, texts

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
        """What a language lacks is said in English, and what English lacks in one that has it."""
        return {key: text for one in (*reversed(texts.LANGUAGES), language) for key, text in _words(self.folder / "words" / f"{one}.json").items()}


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


def _words(path: Path) -> dict[str, str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError as error:
        raise ValueError(f"{path.name}: {error}") from None
