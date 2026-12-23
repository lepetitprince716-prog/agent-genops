"""What somebody wrote: in which language, what of it is lettering, and which words of it are known."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from typing import Literal

Language = Literal["zh", "ja", "ko"]
HERE = Path(__file__).resolve().parent
_KANA, _HANGUL, _HAN = r"\u3040-\u30ff\uff66-\uff9f", r"\u1100-\u11ff\u3130-\u318f\uac00-\ud7af", r"\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003134f"
FOREIGN = re.compile(f"[{_KANA}{_HANGUL}{_HAN}]")
LETTERING = re.compile(r"\"([^\"\n]+)\"|“([^”\n]+)”|「([^」\n]+)」|『([^』\n]+)』|《([^》\n]+)》|‘([^’\n]+)’")
_AFTER_ONE_SYLLABLE = r"(?=(?:이|가|을|를|은|는|에|에서|의|과|와|도|로|으로|만|이랑|랑|하고)?(?:$|[^\uac00-\ud7af]))"
_TRADITIONAL = str.maketrans(*(HERE / "traditional.txt").read_text(encoding="utf-8").split())


def without_lettering(words: str) -> str:
    return LETTERING.sub(" ", words)


def is_foreign(words: str) -> bool:
    """Whether a model that reads only English would miss some of it. What stands in quotation marks is to be drawn, not understood."""
    return bool(FOREIGN.search(without_lettering(words)))


def language(words: str) -> Language:
    """Kana or Hangul settle it. Signs alone are Japanese only when our Japanese list knows more of them than the Chinese one."""
    plain = without_lettering(words)
    kana, hangul = (len(re.findall(f"[{script}]", plain)) for script in (_KANA, _HANGUL))
    if kana or hangul:
        return "ko" if hangul > kana else "ja"
    chinese, japanese = (sum(len(word) for word, _ in _known_in(plain, its)) for its in ("zh", "ja"))
    return "ja" if japanese > chinese else "zh"


def lettering(words: str) -> list[str]:
    return [next(filter(None, found)) for found in LETTERING.findall(words)]


def is_mostly_english(words: str) -> bool:
    """A Latin word weighs as much as two signs of another script."""
    plain = without_lettering(words)
    return len(re.findall(r"[A-Za-z][A-Za-z'-]*", plain)) * 2 > len(FOREIGN.findall(plain))


def known_words(words: str) -> list[tuple[str, str]]:
    """The words of ours that stand in it with their English, in their order. The longest one counts where several begin."""
    return _known_in(without_lettering(words), language(words))


def _known_in(text: str, its: Language) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    pattern, english = _known(its)
    for match in pattern.finditer(text.translate(_TRADITIONAL) if its == "zh" else text):
        said = text[match.start():match.end()]
        if said not in (word for word, _ in found):
            found.append((said, english[match[0]]))
    return found


@lru_cache(maxsize=None)
def _known(its: Language) -> tuple[re.Pattern[str], dict[str, str]]:
    english: dict[str, str] = json.loads((HERE / "known" / f"{its}.json").read_text(encoding="utf-8"))
    longest = sorted(english, key=len, reverse=True)
    if its == "ko":  # its words begin after a space, and one syllable stands inside countless others
        return re.compile(r"(?<![\uac00-\ud7af])(?:" + "|".join(word + _AFTER_ONE_SYLLABLE if len(word) == 1 else re.escape(word) for word in longest) + ")"), english
    if its == "ja":  # one sign beside another is a part of a longer word or of a name
        return re.compile("|".join(rf"(?<![{_HAN}]){word}(?![{_HAN}])" if len(word) == 1 else re.escape(word) for word in longest)), english
    return re.compile("|".join(map(re.escape, longest))), english


@lru_cache(maxsize=1)
def everyday_words() -> frozenset[str]:
    """English words that are no names, as far as our own lists use them."""
    texts = (path.read_text(encoding="utf-8") for path in (HERE / "known").glob("*.json"))
    return frozenset({"a", "an", "the", "some", "many", "with", "its", "their", "there"} | {word for text in texts for word in re.findall(r"(?<![\w'])[a-z]+", text)})
