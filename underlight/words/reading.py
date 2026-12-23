"""What somebody wrote: in which language, what of it is lettering, and which words of it are known."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from .names import names_in
from .places import with_places

Language = Literal["zh", "ja", "ko", "other"]
"""`other` is every language we have no list of words for."""
HERE = Path(__file__).resolve().parent
_KANA, _HANGUL, _HAN = r"\u3040-\u30fa\u30fc-\u30ff\uff66-\uff9f", r"\u1100-\u11ff\u3130-\u318f\uac00-\ud7af", r"\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003134f"
_LATIN = r"A-Za-z\u00aa\u00b5\u00ba\u00c0-\u02ff\u1d00-\u1dbf\u1e00-\u1eff\u2071\u207f\u2090-\u209c\u2c60-\u2c7f\ua722-\ua7ff\uab30-\uab6f\ufb00-\ufb06\uff21-\uff3a\uff41-\uff5a"
_SIGNS = r"\W\d_\u00b2\u00b3\u00b9\u00bc-\u00be\u2070-\u218f\u2460-\u24ff\u2776-\u2793"
_OTHER = f"[^{_LATIN}{_SIGNS}{_KANA}{_HANGUL}{_HAN}]"
"""A letter of any other script. One alone is a sign, such as an omega, and no word."""
FOREIGN = re.compile(f"(?:[{_KANA}{_HANGUL}{_HAN}]|{_OTHER}(?=[^{_LATIN}{_SIGNS}{_KANA}{_HANGUL}{_HAN}]|[\u0300-\u1cff])|(?<={_OTHER}){_OTHER})")
LETTERING = re.compile(r"\"([^\"\n]+)\"|“([^”\n]+)”|「([^」\n]+)」|『([^』\n]+)』|《([^》\n]+)》|‘([^’\n]+)’|«([^»\n]+)»|„([^“”\n]+)[“”]")
_AFTER_ONE_SYLLABLE = r"(?=(?:이|가|을|를|은|는|에|에서|의|과|와|도|로|으로|만|이랑|랑|하고)?(?:$|[^\uac00-\ud7af]))"
_LAUGHTER = re.compile(r"[ㅋㅎㅠㅜ]{2,}|(?<![a-z])w{2,}(?![a-z.])|[（(]笑[）)]|哈{3,}|[~～♪♡♥]+")
_LETTERS = re.compile(f"[{_KANA}{_HANGUL}{_HAN}A-Za-z]")
_SQUARE = re.compile(f"[{_KANA}{_HANGUL}{_HAN}]")
_WORD = re.compile(f"[{_LATIN}]+(?:['’-][{_LATIN}]+)*")
_SURELY = {"the", "with", "and", "of", "from", "into", "wearing"}
"""Words of English that hardly any other language in Latin letters has."""
_NOTHING = 5
"""So many letters without one known word in them are no sentence."""
_TRADITIONAL = str.maketrans(*(HERE / "traditional.txt").read_text(encoding="utf-8").split())


def without_lettering(words: str) -> str:
    return LETTERING.sub(" ", words)


def is_foreign(words: str) -> bool:
    """Whether a model that reads only English would miss some of it. What stands in quotation marks is to be drawn, not understood."""
    return bool(FOREIGN.search(without_lettering(words)))


def perhaps_foreign(words: str) -> bool:
    """Latin letters, and most of the words are not in our lists of English. The encoder is asked then, see `english.py`."""
    said = [word.lower() for word in _WORD.findall(without_lettering(words)) if len(word) > 1]
    if len(said) < 2 or is_foreign(words) or _SURELY & {*said}:
        return False
    return 2 * sum(any(form in everyday_words() for form in (word, word.removesuffix("s"), word.removesuffix("ing"))) for word in said) < len(said)


def without_laughter(words: str) -> str:
    kept = [(quoted.start(), quoted.end()) for quoted in LETTERING.finditer(words)]
    return _LAUGHTER.sub(lambda its: its[0] if any(start <= its.start() < end for start, end in kept) else " ", words)


def is_noise(words: str) -> bool:
    return language(words) != "other" and not known_words(words) and len(_LETTERS.findall(without_lettering(words))) >= _NOTHING


def language(words: str) -> Language:
    """Kana or Hangul settle it. Signs alone are Japanese only when our Japanese list knows more of them than the Chinese one."""
    plain = without_lettering(words)
    kana, hangul = (len(re.findall(f"[{script}]", plain)) for script in (_KANA, _HANGUL))
    if kana or hangul:
        return "ko" if hangul > kana else "ja"
    if not _SQUARE.search(plain):
        return "other"
    chinese, japanese = (sum(len(word) for word, _ in _known_in(plain, its)) for its in ("zh", "ja"))
    return "ja" if japanese > chinese else "zh"


def lettering(words: str) -> list[str]:
    return [next(filter(None, found)) for found in LETTERING.findall(words)]


def is_mostly_english(words: str) -> bool:
    """A Latin word weighs as much as two signs of a square script, or one word of any other."""
    plain = without_lettering(words)
    others = sum(bool(FOREIGN.search(word)) for word in _SQUARE.sub(" ", plain).split())
    return len(re.findall(r"[A-Za-z][A-Za-z'-]*", plain)) > len(_SQUARE.findall(plain)) / 2 + others


def known_words(words: str) -> list[tuple[str, str]]:
    """The words of ours that stand in it with their English, in their order. The longest one counts where several begin."""
    return _known_in(without_lettering(words), its) if (its := language(words)) != "other" else []


def names(words: str) -> list[tuple[str, str]]:
    if (its := language(words)) == "other":
        return []
    text = simplified(without_lettering(words), its)
    return [(without_lettering(words)[at:at + len(name)], english) for at, name, english in _names_in(text, its)]


def _known_in(words: str, its: Language) -> list[tuple[str, str]]:
    text, english = simplified(words, its), _known(its)[1]
    people = {at: (name, its_english) for at, name, its_english in _names_in(text, its)}
    for at, (name, _) in people.items():
        text = text[:at] + " " * len(name) + text[at + len(name):]
    places = {match.start(): (match[0], english[match[0]]) for match in _known(its)[0].finditer(text)} | people
    if its == "zh":
        places |= _one_sign_before(text, places)
    found = {words[at:at + len(word)]: its_english for at, (word, its_english) in sorted(with_places(text, its, places).items())}
    return [*found.items()]


def _one_sign_before(text: str, places: dict[int, tuple[str, str]]) -> dict[int, tuple[str, str]]:
    """In `胖橘猫` and `木招牌` one sign says how the thing is. Alone it is a part of countless other words."""
    taken = {at + number for at, (word, _) in places.items() for number in range(len(word))}
    return {at - 1: (text[at - 1], _before()[text[at - 1]]) for at, (_, english) in places.items() if at and at - 1 not in taken and text[at - 1] in _before() and not re.match(r"\w+ing\b|in |on |at |under ", english)}


def _names_in(text: str, its: Language) -> list[tuple[int, str, str]]:
    """A word that is at least as long and begins at the same place is no name: a prince is not Mr Wang."""
    pattern = _known(its)[0]
    return [found for found in names_in(text, its) if not (word := pattern.match(text, found[0])) or len(word[0]) < len(found[1])]


def simplified(text: str, its: Language) -> str:
    return text.translate(_TRADITIONAL) if its == "zh" else text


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
def _before() -> dict[str, str]:
    return json.loads((HERE / "before.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def everyday_words() -> frozenset[str]:
    """English words that are no names, as far as our own lists use them."""
    texts = (path.read_text(encoding="utf-8") for path in (HERE / "known").glob("*.json"))
    return frozenset({"a", "an", "the", "some", "many", "with", "its", "their", "there"} | {word for text in texts for word in re.findall(r"(?<![\w'])[a-z]+", text)})
