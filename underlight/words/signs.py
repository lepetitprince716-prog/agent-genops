"""Letters that shall stand in the picture itself, and which models write them."""
from __future__ import annotations

import re

from .reading import LETTERING

WRITES = {
    "moss": "any",
    "krea2": "latin",
    "anima": "",
}
"""By the paper on writing for a model: `any` letters, only `latin` ones, or none. Of a model that is not named here nothing is claimed."""
_TITLES = "《‘"
"""What stands between these is mostly the name of a book or a word somebody stresses."""
_LATIN = re.compile(r"[\x20-\u024f\u1e00-\u1eff\u2010-\u2026]*")


def signs(words: str) -> list[str]:
    return [next(filter(None, found.groups())).strip() for found in LETTERING.finditer(words) if found[0][0] not in _TITLES]


def unwritten(writing: str, words: str) -> list[str]:
    """The signs in these words that would come out as invented strokes."""
    able = WRITES.get(writing, "any")
    return [] if able == "any" else [sign for sign in signs(words) if sign and not (able == "latin" and _LATIN.fullmatch(sign))]
