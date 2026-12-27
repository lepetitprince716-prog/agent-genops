"""The colours a person or their AI sets: `{"3": "#c23a2e", "#ffffff": "#f4e9d8"}`. A number is one area, a colour is every area that has it."""
from __future__ import annotations

import json
import re
from typing import Any

from ..hub import Repair, Trouble

_COLOUR = re.compile(r"#[0-9a-f]{6}")
_SHORT = re.compile(r"#[0-9a-f]{3}")


def read(given: Any) -> dict[str, str]:
    if isinstance(given, str):
        try:
            given = json.loads(given or "{}")
        except ValueError:
            given = None
    if not isinstance(given, dict):
        raise Trouble("wrong_chart", Repair("colour_areas"), given=str(given)[:80])
    return {_place(old): _colour(new) for old, new in given.items()}


def _place(given: Any) -> str:
    said = str(given).strip()
    return str(int(said)) if said.isdecimal() else _colour(said)


def _colour(given: Any) -> str:
    said = str(given).strip().lower()
    if _SHORT.fullmatch(said):
        said = "#" + "".join(letter * 2 for letter in said[1:])
    if not _COLOUR.fullmatch(said):
        raise Trouble("wrong_chart", Repair("colour_areas"), given=str(given)[:80])
    return said
