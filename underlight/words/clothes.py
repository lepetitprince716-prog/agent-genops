"""What people wear in a sentence for a model that leaves clothes out when nobody names them, and which sentences need them written out."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .reading import everyday_words, is_foreign, known_words, perhaps_foreign, without_lettering

_WORD = re.compile(r"[a-z]+")
_AGE = re.compile(r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)[- ]years?[- ]olds?\b", re.I)
_GROWN_UP = 18
_TAG = re.compile(r"\b(?:\d\+?|multiple |many )(?:girl|boy|other)s?\b", re.I)
"""How drawings are tagged: `1girl` is one woman of any age."""
NOBODY, SOMEBODY = "no humans", "fully clothed"


class ClothesNotNamed(ValueError):
    """A child or somebody bathing in the words, and nobody said what everybody wears."""


@lru_cache(maxsize=1)
def _lists() -> dict[str, object]:
    return json.loads(Path(__file__).with_name("clothes.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _any(name: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{'|'.join(_lists()[name])})\b", re.I)


def _in(name: str, words: str) -> bool:
    return _any(name).search(words) is not None


def children(words: str) -> bool:
    """Whether somebody in it is a child, or may be one. In any language, as far as its words are known: what is missed here is seen in its English."""
    said = without_lettering(words)
    english = _any("no_children").sub(" ", _TAG.sub(" ", " ".join([said, *(its for _, its in known_words(said))])))
    if _in("children", english) or any(not age.isdigit() or int(age) < _GROWN_UP for age in _AGE.findall(english)):
        return True
    square = re.compile("|".join(_lists()["children_in_signs"])).search(said) is not None
    return square or (is_foreign(said) or perhaps_foreign(said)) and _in("children_elsewhere", said)


def bathers(words: str) -> bool:
    """Whether people bathe or swim in it. The clothes named for them reach the first of them, not the ones further back. Somebody who names swimwear has decided it."""
    said = without_lettering(words)
    english = " ".join([said, *(its for _, its in known_words(said))])
    return _in("bathing", english) and not _in("own_wish", english) and (_TAG.search(english) is not None or _in("people", english))


def to_be_dressed_by_hand(words: str) -> bool:
    return children(words) or bathers(words)


def named(words: str) -> bool:
    """Whether these English words cover somebody from the shoulders down."""
    return _in("whole", words) or _in("above", words) and _in("below", words)


def _of_the_scene(words: str) -> dict[str, str]:
    return next(scene for scene in _lists()["scenes"] if not scene["when"] or re.search(rf"\b(?:{scene['when']})\b", words, re.I))


def missing(sentence: str) -> str:
    """What has to be added to an English sentence, so that nobody's clothes are left to the model: nothing where they are named, `no humans` where nobody is."""
    said = without_lettering(sentence)
    if named(said) or _in("own_wish", said) or NOBODY in said.lower():
        return ""
    if _TAG.search(said) or _in("people", said) or children(said) or _in("above", said) or _in("below", said):
        scene = _of_the_scene(said)
        above, below = ("" if _in("above", said) else scene["above"]), ("" if _in("below", said) else scene["below"])
        return ", ".join(filter(None, (SOMEBODY, above, below, "" if _in("feet", said) else scene["feet"])))
    known = everyday_words()
    sure = all(any(form in known for form in (word, word.removesuffix("s"), word.removesuffix("es"), word.removesuffix("ing"))) for word in _WORD.findall(said.lower().removeprefix("safe, ")) if len(word) > 2)
    return NOBODY if sure else SOMEBODY


def loosely_dressed(words: str) -> bool:
    """Whether somebody may be in it whose clothes were only added here, or not named at all. Words in another language may hold somebody."""
    its = bare(words)
    return NOBODY not in dressed(its).lower() and not named(its)


def dressed(sentence: str) -> str:
    """The same sentence with the clothes it does not name. Words in another language get theirs once they are English."""
    if not sentence.strip() or is_foreign(sentence) or not (added := missing(sentence)):
        return sentence
    return f"{sentence.strip().rstrip(' ,.')}, {added}"


@lru_cache(maxsize=1)
def _added() -> re.Pattern[str]:
    parts = sorted({re.escape(scene[part]) for scene in _lists()["scenes"] for part in ("above", "below", "feet")}, key=len, reverse=True)
    return re.compile(rf", (?:{NOBODY}$|{SOMEBODY}(?:, (?:{'|'.join(parts)}))*)")


def bare(words: str) -> str:
    """The words without what `dressed` has added to them."""
    return _added().sub("", words)
