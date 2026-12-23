"""What a wish says about skin. Another light, another colour or somebody else: then a new shade on a face is what was asked for. A blush or mud: that stays, and the skin beside it does not change."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, NamedTuple

from .. import words as reading

_STAYS = re.compile(
    r"[^.;,\n]*\b(?:keep|keeps|keeping|same|unchanged|without chang\w+|stays?|do not change|don't change)\b[^.;\n]*"
    r"|[^。；;，,\n]*(?:保持|保留|不变|不變|不要改|一样|一樣|そのまま|変えない|変えず|同じ|그대로|유지|바꾸지)[^。；;，,\n]*",
    re.IGNORECASE,
)


class Mistake(NamedTuple):
    """`most` is the largest shift in lightness and colour that a model makes by itself under this wish. 0: every shift was asked for. `beside`: something was asked for on the skin."""

    most: float
    beside: bool = False


_ANY, _LITTLE, _NONE = Mistake(16.0), Mistake(8.0, True), Mistake(0.0)
"""How far a model was seen to move skin by itself, and how far where nobody here can read the wish."""


def by_itself(wish: str) -> Mistake:
    said = _STAYS.sub(" ", wish)
    its = reading.language(said)
    named = lambda what: any(pattern.search(said) for language, pattern in _words(what).items() if language in ("en", its))
    if named("another_shade"):
        return _NONE
    if named("on_the_skin"):
        return Mistake(_ANY.most, True)
    return _LITTLE if reading.perhaps_foreign(said) or reading.is_foreign(said) and its == "other" else _ANY


@lru_cache(maxsize=2)
def _words(what: Literal["another_shade", "on_the_skin"]) -> dict[str, re.Pattern[str]]:
    lists = json.loads(Path(__file__).with_name("asked.json").read_text(encoding="utf-8"))[what]
    return {language: re.compile(one, re.IGNORECASE) for language, one in lists.items()}
