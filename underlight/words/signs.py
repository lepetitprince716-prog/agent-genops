"""Letters that shall stand in the picture itself, and which models write them."""
from __future__ import annotations

import re

from .reading import ABOUT_A_SIGN, LETTERING, WRITTEN_THERE

WRITES: dict[str, set[str]] = {
    "moss": {"latin", "cyrillic", "simplified"},
    "krea2": {"latin"},
    "anima": set(),
}
"""By the paper on writing for a model: the scripts it writes right at least three times in four, counted on drawn signs. Of a model that is not named here nothing is claimed."""
_TITLES = "《‘'"
"""What stands between these is mostly the name of a book or a word somebody stresses, unless the words around it say that it is written there."""
_LATIN = re.compile(r"[\x20-\u024f\u1e00-\u1eff]")
_CYRILLIC = re.compile(r"[\u0400-\u052f]")
_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003134f]")


def signs(words: str) -> list[str]:
    return [*dict.fromkeys(next(filter(None, found.groups())).strip() for found in LETTERING.finditer(words) if found[0][0] not in _TITLES or WRITTEN_THERE.search(words[:found.start()]) or ABOUT_A_SIGN.match(words[found.end():]))]


def unwritten(writing: str, words: str) -> list[str]:
    """The signs in these words whose letters are likely to come out wrong."""
    able = WRITES.get(writing)
    return [] if able is None else [sign for sign in signs(words) if sign and not _scripts(sign) <= able]


def _scripts(sign: str) -> set[str]:
    return {_script(letter) for letter in sign if letter.isalpha()} or {"latin"}


def _script(letter: str) -> str:
    if _LATIN.match(letter):
        return "latin"
    if _CYRILLIC.match(letter):
        return "cyrillic"
    return "simplified" if _HAN.match(letter) and _in_simplified(letter) else "other"


def _in_simplified(letter: str) -> bool:
    """GB 2312 holds the simplified form of a character and neither the traditional nor the Japanese one."""
    try:
        return bool(letter.encode("gb2312"))
    except UnicodeEncodeError:
        return False
