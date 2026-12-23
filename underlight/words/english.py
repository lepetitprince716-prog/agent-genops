"""Puts a sentence into English with a small language model that knows a few hundred words of ours, and catches it when it wanders off."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import lru_cache

from .reading import FOREIGN, HERE, LETTERING, everyday_words, is_foreign, is_mostly_english, known_words, language, lettering, names

Ask = Callable[[str, int], str]
"""Goes on writing after the words it is given, for so many tokens at most."""
Known = list[tuple[str, str]]
_HEAD = "A translator puts ideas for pictures into plain English. Every person, animal, thing, place, colour and light is kept. Nothing is added. The words that are given are used.\n\n"
_LONG = 70
_SENTENCE = re.compile(r"(?<=[。！？!?\n])\s*|(?<=[다요죠까]\.)\s+")
_CLAUSE = re.compile(r"[，、；;,\n]\s*|(?<=[。！？!?])\s*")
_ENDS = "。．.,，、；;：: \n"
_COUNTED = {"1": ("one", "a", "an"), "2": ("two", "pair", "couple"), "3": ("three",), "4": ("four",), "5": ("five",), "6": ("six",), "7": ("seven",), "8": ("eight",), "9": ("nine",), "10": ("ten",), "11": ("eleven",), "12": ("twelve", "dozen")}
_QUOTED = re.compile(r"[\"“「『']([^\"“”「」『』\n]*)[\"”」』']")


_YOUNG = re.compile(r"\b(a |the |)(?!(?:wo)?man|mother|father|parent|couple|sister|brother|her|his|it|friend)([a-z]+)'s baby\b", re.I)
"""A dragon's baby is drawn as a human one."""


class NotUnderstood(Exception):
    """The model gave nothing that could be used."""


def in_english(words: str, ask: Ask) -> str:
    """Line by line. What is English already stays as it is, and in a sentence that is mostly English only the rest is put into it."""
    return "\n".join(_line(line, ask) if is_foreign(line) else line for line in words.strip().split("\n"))


def _line(line: str, ask: Ask) -> str:
    if is_mostly_english(line):
        return _pieces(line, ask)
    if len(line) <= _LONG:
        return _whole(line, ask)
    return " ".join(f"{_whole(part, ask).rstrip('.')}." for part in _parts(line))


def _parts(line: str) -> list[str]:
    """Sentences, as many together as the model can hold at once."""
    parts: list[str] = []
    for sentence in filter(str.strip, _SENTENCE.split(line)):
        if parts and len(parts[-1]) + len(sentence) <= _LONG:
            parts[-1] += sentence
        else:
            parts.append(sentence)
    return parts


def _pieces(line: str, ask: Ask) -> str:
    foreign = re.compile(f"{FOREIGN.pattern}(?:[^A-Za-z\"“「『]*{FOREIGN.pattern})?")
    kept = [(quoted.start(), quoted.end()) for quoted in LETTERING.finditer(line)]
    said, at = [], 0
    for piece in foreign.finditer(line):
        if any(start <= piece.start() < end for start, end in kept):
            continue
        english = _only_word(piece[0]) or _whole(piece[0], ask)
        before, after = line[at:piece.start()], line[piece.end():piece.end() + 1]
        said += [before, " " if before and before[-1].isalnum() else "", goes_on(english), " " if after.isalnum() else ""]
        at = piece.end()
    return re.sub(r"\b(\w+) \1\b", r"\1", "".join([*said, line[at:]]))


def _whole(words: str, ask: Ask) -> str:
    words = words.strip()
    alone = known_words(words)
    people = {english for _, english in names(words)}
    tries: list[tuple[int, str]] = []
    lost = alone
    for way in (_as_it_is, _with_english_words_in_it, _clause_by_clause):
        if (answer := way(words, lost, ask)) is None or (english := _usable(words, answer)) is None:
            continue
        lost, strayed = _lost(alone, english, people), _strayed(alone, english)
        if not lost and not strayed:
            return english
        tries.append((len(lost) + len(strayed), english))
        lost = lost or alone
    if (not tries or len(alone) == 1 and lost) and (only := _only_word(words)):
        return only
    if not tries:
        raise NotUnderstood(words)
    return min(tries, key=lambda one: one[0])[1]


def _only_word(words: str) -> str:
    known = known_words(words)
    return known[0][1] if len(known) == 1 and known[0][0] == words.strip(_ENDS) else ""


def _as_it_is(words: str, _: Known, ask: Ask) -> str:
    return ask(_asked(words), _room(words))


def _with_english_words_in_it(words: str, lost: Known, ask: Ask) -> str | None:
    """What it would not take from the list it copies from the sentence."""
    for word, english in lost:
        words = words.replace(word, f" {english.split(',')[0]} ")
    return ask(_asked(words), _room(words)) if lost else None


def _clause_by_clause(words: str, _: Known, ask: Ask) -> str | None:
    clauses = [clause for clause in _CLAUSE.split(words) if clause.strip(_ENDS)]
    if len(clauses) < 2:
        return None
    first, *more = (ask(_asked(clause), _room(clause)).split("\n")[0].strip(_ENDS) for clause in clauses)
    return ", ".join([first, *map(goes_on, more)])


def goes_on(english: str) -> str:
    """The beginning of a sentence in the middle of one. Names keep their capital."""
    first = re.match(r"[A-Z][a-z]*\b", english)
    return english[0].lower() + english[1:] if first and first[0].lower() in everyday_words() else english


def _room(words: str) -> int:
    return 24 + int(len(words) * 1.8)


def _asked(words: str) -> str:
    said = LETTERING.sub(lambda its: f'"{next(filter(None, its.groups()))}"', words.replace("\n", " "))
    return _HEAD + "".join(f"{_idea(idea)} {english}\n\n" for idea, english in _shots(language(words))) + _idea(said)


def _idea(words: str) -> str:
    known = "; ".join(f"{word} = {english}" for word, english in known_words(words))
    return f"Idea: {words}\n" + (f"Words: {known}\n" if known else "") + "English:"


@lru_cache(maxsize=1)
def _all_shots() -> dict[str, list[list[str]]]:
    return json.loads((HERE / "shots.json").read_text(encoding="utf-8"))


def _shots(its: str) -> list[list[str]]:
    return _all_shots()[its]


def _usable(words: str, answer: str) -> str | None:
    """The answer with the lettering as it was, or nothing when it is empty, endless, a copy of an example, or still foreign."""
    english = answer.lstrip().split("\n")[0].strip()
    english = _YOUNG.sub(r"\1baby \2", _lettered(words, english.rstrip(_ENDS)))
    plain = LETTERING.sub(" ", english)
    if not re.search("[A-Za-z]{2}", plain) or FOREIGN.search(plain):
        return None
    if "\n" not in answer.strip() and len(english) > 60 + len(words) * 8 or _goes_round(plain):
        return None
    if any(english == shot[1].rstrip(_ENDS) for shot in _shots(language(words))):
        return None
    missing = [name for name in re.findall(r"[A-Za-z][A-Za-z0-9'-]+", LETTERING.sub(" ", words)) if name.lower() not in plain.lower()]
    if missing or not _counts(words, plain):
        return None
    return english


def _lettered(words: str, english: str) -> str:
    """What is to be drawn as letters is put back letter for letter."""
    wanted = lettering(words)
    given = iter(wanted)
    put = _QUOTED.sub(lambda its: f'"{next(given, its[1])}"', english) if wanted else english
    left = [*given]
    return put + "".join(f', with the words "{one}"' for one in left)


def _goes_round(plain: str) -> bool:
    said = re.findall(r"[a-z']+", plain.lower())
    fours = [tuple(said[at:at + 4]) for at in range(len(said) - 3)]
    clauses = [clause.strip().lower() for clause in plain.split(",") if len(clause.split()) > 1]
    return any(fours.count(four) > 2 for four in {*fours}) or len({*clauses}) < len(clauses)


def _counts(words: str, plain: str) -> bool:
    said = {*re.findall(r"[a-z]+|\d+", plain.lower())}
    return all(number in said or said & {*_COUNTED.get(number, ())} for number in re.findall(r"\d+", LETTERING.sub(" ", words)))


_SMALL = {"the", "with", "and", "from", "for", "its", "over", "under", "eyes", "hair", "large", "small", "old", "people"}


def _lost(known: Known, english: str, people: set[str]) -> Known:
    """Known words of which nothing arrived, and names that are not whole. A bookstore is a bookshop, and who sits is sitting."""
    said = {word[:4] for word in _parts_of(english)}
    return [(word, its) for word, its in known if (its not in english if its in people else (parts := _parts_of(its)) and not {part[:4] for part in parts} & said)]


_GUESTS = {"penguin", "astronaut", "cat", "fox", "shiba", "puppy", "shrine", "maiden", "torii", "tofu", "sword", "umbrella", "keyboard", "qipao", "hanbok", "yukata", "library", "bamboo"}


def _strayed(known: Known, english: str) -> set[str]:
    """Things out of the examples that nobody asked for. A penguin likes to come along."""
    asked = {part[:4] for _, one in known for part in _parts_of(one)}
    return {guest for guest in _parts_of(english) if guest in _GUESTS and guest[:4] not in asked}


def _parts_of(english: str) -> set[str]:
    return {_stem(word) for word in {*re.findall(r"[a-z]{3,}", english.lower().replace("-", ""))} - _SMALL}


def _stem(word: str) -> str:
    """Sits and sitting, rides and riding."""
    return re.sub(r"(?<=[a-z]{3})(?:es|ed|s|e)$", "", re.sub(r"(?<=[a-z]{2})(?:([bdgmnpt])\1|(?<=[a-z]{3}))ing$", r"\1", word))
