"""Whether a wish is about the light, the colour of the skin or who is there. Then a new shade on a face is what was asked for."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .. import words as reading

_STAYS = re.compile(
    r"[^.;,\n]*\b(?:keep|keeps|keeping|same|unchanged|without chang\w+|stays?|do not change|don't change)\b[^.;\n]*"
    r"|[^。；;，,\n]*(?:保持|保留|不变|不變|不要改|一样|一樣|そのまま|変えない|変えず|同じ|그대로|유지|바꾸지)[^。；;，,\n]*",
    re.IGNORECASE,
)
_ANY, _LITTLE, _NONE = 16.0, 8.0, 0.0
"""How far a model was seen to move skin by itself, and how far where nobody here can read the wish."""


def by_itself(wish: str) -> float:
    """The largest shift in lightness and colour that is a mistake of the model under this wish. 0: every shift was asked for."""
    said = _STAYS.sub(" ", wish)
    its = reading.language(said)
    if any(pattern.search(said) for language, pattern in _about_light().items() if language in ("en", its)):
        return _NONE
    unread = reading.perhaps_foreign(said) or reading.is_foreign(said) and its == "other"
    return _LITTLE if unread else _ANY


@lru_cache(maxsize=1)
def _about_light() -> dict[str, re.Pattern[str]]:
    lists = json.loads(Path(__file__).with_name("asked.json").read_text(encoding="utf-8"))
    return {language: re.compile(one, re.IGNORECASE) for language, one in lists.items()}
