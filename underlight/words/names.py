"""Names of people, which the encoder would otherwise guess from their signs."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_HAN, _KATAKANA, _HANGUL = r"\u3400-\u9fff", r"\u30a0-\u30ff", r"\uac00-\ud7af"
_AFTER_KOREAN = r"(?=(?:이)?(?:가|를|는|은|을|와|과|랑|의|도|에게|한테|야|아|씨|네|만|하고)?(?:$|[^\uac00-\ud7af]))"


def names_in(text: str, its: str) -> list[tuple[int, str, str]]:
    """Where a name begins, the name, and how it is written in English. Chinese has to come in simplified characters."""
    pattern, read = _names()[its]
    return [(found.start(), found[0], read(found)) for found in pattern.finditer(text)]


@lru_cache(maxsize=1)
def _names():
    lists = json.loads((Path(__file__).resolve().parent / "names.json").read_text(encoding="utf-8"))
    chinese, japanese, korean = lists["zh"], lists["ja"], lists["ko"]
    signs = "".join(chinese["given"])
    any_of = lambda names: "|".join(sorted(names, key=len, reverse=True))  # noqa: E731

    def in_pinyin(found: re.Match) -> str:
        family = chinese["family"].get(found["family"], "")
        return f"{family} {''.join(chinese['given'][sign] for sign in found['given']).capitalize()}" if family else "Xiao" + chinese["given"][found["little"]]

    def as_written(names):
        return lambda found: " ".join(names[found[part]] for part in ("family", "given") if found[part])

    return {
        "zh": (re.compile(rf"(?:(?<![{_HAN}])|(?<=[和与跟叫给被让]))(?P<family>{any_of(chinese['family'])})(?P<given>[{signs}]{{1,2}})(?![的地色])|(?<!大)小(?P<little>[{chinese['little']}])(?![色花伞帽])"), in_pinyin),
        "ja": (re.compile(rf"(?<![{_HAN}])(?=[{_HAN}])(?P<family>{any_of(japanese['family'])})?(?P<given>{any_of(japanese['given'])})?(?<=[{_HAN}])(?=[君様]|[^{_HAN}]|$)"
                          rf"|(?<![{_KATAKANA}])(?P<sound>{any_of(japanese['sound'])})(?![{_KATAKANA}])"), lambda found: japanese["sound"][found["sound"]] if found["sound"] else as_written(japanese["family"] | japanese["given"])(found)),
        "ko": (re.compile(rf"(?<![{_HANGUL}])(?P<family>{any_of(korean['family'])})?(?P<given>{any_of(korean['given'])}){_AFTER_KOREAN}"), as_written(korean["family"] | korean["given"])),
    }
