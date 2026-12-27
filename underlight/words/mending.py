"""Puts what an answer left out back into it: a describing word goes to its thing, a time or a deed to the end."""
from __future__ import annotations

import re

Known = list[tuple[str, str]]
_PLACE = re.compile(r"^(?:on|under|in front of|in|behind|beside) (?:the )?")
_DESCRIBING = frozenset(
    "white black red blue green yellow orange pink purple violet brown grey golden silver beige pale dark bright light colourful transparent emerald azure crimson "
    "wooden iron stone bronze metal glass paper cloth leather brick straw bamboo jade clay ice knitted porcelain rusty broken worn torn ragged cracked dusty dirty muddy clean shiny sparkling wet soaked dry "
    "empty round square curved pointed long short tall tiny huge giant large big small little old young new brand ancient modern retro shabby abandoned ruined narrow wide steep deep thick thin fat chubby plump slim "
    "fluffy furry soft smooth curly withered blooming fallen floating flying burning glowing frozen stray wild sleepy tired exhausted angry sad happy shy lonely quiet peaceful noisy crowded lively deserted eerie "
    "mysterious magical cute beautiful pretty handsome elegant scary cozy warm cold hot dim gloomy steaming foggy rainy snowy starry snow-covered pure jet pitch navy sky deep fresh wine blood".split()
)
TIMES = frozenset(
    "morning noon afternoon evening dusk dawn night midnight daybreak sunset sunrise spring summer autumn winter monday weekend "
    "rain drizzle rainstorm thunderstorm snow blizzard fog mist wind breeze storm sunlight moonlight starlight moon stars rainbow lightning backlight".split()
)
_AT_MOST = 4
_BEFORE_A_VOWEL = re.compile(r"\b(a|an) (?=([a-z]+))", re.I)
_SOUNDS = {"unicorn": "a", "uniform": "a", "university": "a", "ukulele": "a", "one": "a", "european": "a", "hour": "an", "honest": "an"}


def describes(english: str) -> bool:
    return {*english.lower().split()} <= _DESCRIBING


def is_light(english: str) -> bool:
    """What can be put back without asking again: it changes neither who is there nor what they do."""
    return describes(english) or bool({*re.findall("[a-z]+", english.lower())} & TIMES)


def mended(words: str, english: str, known: Known, lost: Known) -> str:
    left = []
    for word, its in lost:
        its = its.split(",")[0]
        thing = describes(its) and _described(words, word, known)
        if thing and (put := _put_before(english, its, thing)):
            english = put
        elif its not in left:
            left.append(" ".join([*_describing(words, word, known), its]))
    left = [one for one in left if not any(other.startswith(f"{one} ") for other in left)]
    return articles(", ".join([english.rstrip(" ,"), *left[:_AT_MOST]]))


def _describing(words: str, word: str, known: Known) -> list[str]:
    """What stands right before a thing and describes it goes along with it."""
    before = words[:max(words.find(word), 0)].rstrip()
    return [its for other, its in known if before.endswith(other) and describes(its) and not describes(word)][:1]


def _described(words: str, word: str, known: Known) -> str:
    """The thing a describing word stands before."""
    after = words.find(word) + len(word)
    nearest = min(((words.find(other, after), its) for other, its in known if words.find(other, after) >= 0 and not describes(its)), default=None)
    return thing_of(nearest[1].split(",")[0]) if nearest and nearest[0] - after <= 2 else ""


def _put_before(english: str, describing: str, thing: str) -> str:
    """`a fox` becomes `a white fox`. A thing of several words is looked for whole, then by its last one."""
    thing = re.split(r" (?:with|of|in|on|and|from) ", thing)[0]
    for part in (thing.split()[-1],) if thing.split()[0].endswith("ing") else (thing, thing.split()[-1]):
        if len(part) > 2 and (found := re.search(rf"\b{re.escape(part)}(?:s|es)?\b", english, re.I)):
            its = found[0] if found.start() else found[0][0].lower() + found[0][1:]
            put = describing if found.start() else describing[0].upper() + describing[1:]
            return f"{english[:found.start()]}{put} {its}{english[found.end():]}"
    return ""


def thing_of(english: str) -> str:
    """Of `on the desk` the desk."""
    return _PLACE.sub("", english)


def undescribed(english: str, known: Known) -> Known:
    """Of `orange cat` only the cat arrived."""
    said, found = english.lower(), []
    for word, its in known:
        first, *rest = thing_of(its.split(",")[0]).split()
        if len(rest) == 1 and first.lower() in _DESCRIBING and first.lower() not in said and re.search(rf"\b{re.escape(rest[0].lower())}", said):
            found.append((word, f"{first} {rest[0]}"))
    return found


def redescribed(english: str, left_out: Known) -> str:
    for _, its in left_out:
        first, thing = its.split()
        english = _put_before(english, first, thing) or english
    return articles(english)


def articles(english: str) -> str:
    def right(found: re.Match) -> str:
        sounds = _SOUNDS.get(found[2].lower()) or ("an" if found[2][0].lower() in "aeiou" else "a")
        return f"{sounds.capitalize() if found[1][0].isupper() else sounds} "

    return _BEFORE_A_VOWEL.sub(right, english)
