"""Puts a sentence into English with a small language model that knows a few hundred words of ours, and catches it when it wanders off."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import lru_cache

from .mending import articles, is_light, mended, redescribed, undescribed
from .places import is_absent, placed
from .others import from_another
from .reading import FOREIGN, HERE, LETTERING, everyday_words, is_foreign, is_mostly_english, is_noise, known_words, language, lettering, lost_names, names, of_one_sign, perhaps_foreign, things, without_laughter
from .unsure import unknown

Ask = Callable[[str, int], str]
"""Goes on writing after the words it is given, for so many tokens at most."""
Known = list[tuple[str, str]]
_HEAD = "A translator puts ideas for pictures into plain English. Every person, animal, thing, place, colour and light is kept. Nothing is added. The words that are given are used.\n\n"
_LONG = 70
_LONG_IN_LETTERS = 200
_SENTENCE = re.compile(r"(?<=[。！？!?\n؟।۔])\s*|(?<=[다요죠까]\.)\s+|(?<=[a-z\u00df-\u1cff]{2}\.)\s+")
_CLAUSE = re.compile(r"[，、；;,\n]\s*|(?<=[。！？!?])\s*")
_AND_THEN = re.compile(r"(?<=[\uac00-\ud7af]고) (?!있|싶|나서|는 )")
_ENDS = "。．.,，、；;：: \n"
_COUNTED = {
    "1": ("one", "a", "an", "first", "january", "alone"), "2": ("two", "pair", "couple", "both", "second", "february"), "3": ("three", "third", "march"), "4": ("four", "fourth", "april"), "5": ("five", "fifth", "may"),
    "6": ("six", "sixth", "june"), "7": ("seven", "seventh", "july"), "8": ("eight", "eighth", "august"), "9": ("nine", "ninth", "september"), "10": ("ten", "tenth", "october", "teenage", "teens"), "11": ("eleven", "november"), "12": ("twelve", "dozen", "december"),
    "13": ("thirteen",), "14": ("fourteen",), "15": ("fifteen",), "16": ("sixteen",), "17": ("seventeen",), "18": ("eighteen",), "19": ("nineteen",), "20": ("twenty", "twenties"), "30": ("thirty", "thirties"), "40": ("forty", "forties"),
    "50": ("fifty", "fifties"), "60": ("sixty", "sixties"), "70": ("seventy", "seventies"), "80": ("eighty", "eighties"), "90": ("ninety", "nineties"), "100": ("hundred",), "1000": ("thousand",),
}
_QUOTED = re.compile(r"(?:[\"“「『]|(?<!\w)')([^\"“”「」『』\n]*)(?:[\"”」』]|'(?!\w))")


_TOO_MUCH = re.compile(r",? with the words? \"([^\"]*)\"")
_YOUNG = re.compile(r"\b(a |the |)(?!(?:wo)?man|mother|father|parent|couple|sister|brother|her|his|it|friend)([a-z]+)'s baby\b", re.I)
"""A dragon's baby is drawn as a human one."""
_OVER = re.compile(r"(\bhold(?:s|ing)? (?:an|the|his|her|its) umbrella) (?:to|for) (?:(?:soak|shelter|cover|protect|shield|keep) (?=an? |the |his |her |its ))?", re.I)


_PEOPLE = {"girl", "boy", "woman", "man", "child", "baby", "mother", "father", "grandmother", "grandfather", "sister", "brother", "student", "teacher", "doctor", "nurse", "chef", "waiter", "officer", "firefighter", "worker", "princess", "prince", "king", "queen", "knight", "witch", "wizard", "samurai", "soldier", "robot", "youngest", "granddaughter", "grandson", "friend"}


class NotUnderstood(Exception):
    """The model gave nothing that could be used."""


def in_english(words: str, ask: Ask) -> str:
    """Line by line. What is English already stays as it is, and in a sentence that is mostly English only the rest is put into it."""
    return "\n".join(_line(line, ask) if is_foreign(line) or perhaps_foreign(line) else line for line in words.strip().split("\n"))


def _line(line: str, ask: Ask) -> str:
    if is_foreign(line) and is_mostly_english(line):
        return _pieces(line, ask)
    most = _LONG_IN_LETTERS if language(line) == "other" else _LONG
    if len(line) <= most:
        return _whole(line, ask)
    parts = _parts(line, most)
    said = [(part, _whole(part, ask)) for part in [part for part in parts if not is_noise(part)] or parts[:1]]
    return line if all(part.strip() == english for part, english in said) else " ".join(f"{english.rstrip('.')}." for _, english in said)


def _parts(line: str, most: int) -> list[str]:
    """Sentences, as many together as the model can hold at once."""
    parts: list[str] = []
    for sentence in filter(str.strip, _SENTENCE.split(line)):
        if parts and len(parts[-1]) + len(sentence) <= most:
            parts[-1] += sentence if most == _LONG else f" {sentence}"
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
    words = without_laughter(words).strip()
    if language(words) == "other":
        return _from_another(words, ask)
    if is_noise(words):
        raise NotUnderstood(words)
    alone = known_words(words)
    people = {english for _, english in names(words)}
    tries: list[tuple[int, str, Known]] = []
    lost = alone
    for way in _ways(words):
        if (answer := way(words, lost, ask)) is None or (english := _usable(words, answer)) is None:
            continue
        english = placed(redescribed(english, undescribed(english, alone)), alone)
        lost, strayed, guessed = _lost(alone, english, people), _strayed(alone, english), invented(words, english)
        if not strayed and not guessed and all(is_light(its) for _, its in lost):
            return mended(words, english, alone, lost)
        tries.append((sum(1 if is_light(its) else 2 for _, its in lost) + 2 * len(strayed) + len(guessed), english, lost))
        lost = lost or alone
    if (not tries or len(alone) == 1 and lost) and (only := _only_word(words)):
        return only
    if not tries:
        raise NotUnderstood(words)
    _, english, lost = min(tries, key=lambda one: one[0])
    return mended(words, english, alone, lost)


def _from_another(words: str, ask: Ask) -> str:
    said = LETTERING.sub(_in_marks, words.replace("\n", " "))
    first = ""
    for answer in from_another(said, is_foreign(words), ask):
        if answer == said:
            return words
        if english := _usable(words, answer):
            if not lost_names(words, english):
                return english
            first = first or english
    if first:
        return first
    raise NotUnderstood(words)


def _ways(words: str) -> tuple[Callable[[str, Known, Ask], str | None], ...]:
    """Where several people each do something of their own, one long answer mixes up who does what."""
    busy = [clause for clause in _clauses(words) if _has_people(clause)]
    whole = (_as_it_is, _with_english_words_in_it)
    return (_clause_by_clause, *whole) if len(busy) > 1 else (*whole, _clause_by_clause)


def _clauses(words: str) -> list[str]:
    """`할아버지는 장기 두고 할머니는 부채질해 줌`: Korean joins what two people do without any sign between them."""
    clauses = []
    for clause in filter(None, _CLAUSE.split(words)):
        parts = _AND_THEN.split(clause)
        clauses += parts if all(map(_has_people, parts)) else [clause]
    return clauses


def _has_people(words: str) -> bool:
    return any({*english.split()} & _PEOPLE for _, english in known_words(words))


def _only_word(words: str) -> str:
    known = known_words(words)
    return known[0][1] if len(known) == 1 and known[0][0] == words.strip(_ENDS) else ""


def _as_it_is(words: str, _: Known, ask: Ask) -> str:
    return ask(_asked(words), _room(words))


def _with_english_words_in_it(words: str, lost: Known, ask: Ask) -> str | None:
    """What it would not take from the list it copies from the sentence."""
    its = language(words)
    for word, english in lost:
        words = words.replace(word, f" {english.split(',')[0]} ")
    return ask(_asked(words, its), _room(words)) if lost else None


def _clause_by_clause(words: str, _: Known, ask: Ask) -> str | None:
    clauses = [clause for clause in _clauses(words) if clause.strip(_ENDS)]
    if len(clauses) < 2:
        return None
    its = language(words)
    first, *more = ((ask(_asked(clause, its), _room(clause)).split("\n")[0] if is_foreign(clause) else clause).strip(_ENDS) for clause in clauses)
    return ", ".join([first, *map(goes_on, more)])


def goes_on(english: str) -> str:
    """The beginning of a sentence in the middle of one. Names keep their capital."""
    first = re.match(r"[A-Z][a-z]*\b", english)
    return english[0].lower() + english[1:] if first and first[0].lower() in everyday_words() else english


def _room(words: str) -> int:
    return 24 + int(len(words) * 1.8)


def _asked(words: str, its: str = "") -> str:
    said = LETTERING.sub(_in_marks, words.replace("\n", " "))
    return _HEAD + "".join(f"{_idea(idea)} {english}\n\n" for idea, english in _shots(its or language(words))) + _idea(said)


def _in_marks(its: re.Match) -> str:
    return f'"{next(filter(None, its.groups()))}"'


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
    english = articles(_OVER.sub(r"\1 over ", _YOUNG.sub(r"\1baby \2", _lettered(words, english.rstrip(_ENDS)))))
    plain = LETTERING.sub(" ", english)
    if not re.search("[A-Za-z]{2}", plain) or FOREIGN.search(plain):
        return None
    if "\n" not in answer.strip() and len(english) > 60 + len(words) * 8 or _goes_round(plain):
        return None
    if language(words) != "other" and any(english == shot[1].rstrip(_ENDS) for shot in _shots(language(words))):
        return None
    ours = {word for word, _ in known_words(words)}
    missing = [name for name in re.findall(r"[A-Za-z][A-Za-z0-9'-]+", LETTERING.sub(" ", words)) if name not in ours and name.lower() not in plain.lower()] if is_foreign(words) else []
    if missing or not _counts(words, plain):
        return None
    return english


def _lettered(words: str, english: str) -> str:
    """What is to be drawn as letters is put back letter for letter."""
    wanted = lettering(words)
    given = iter(wanted)
    put = _QUOTED.sub(lambda its: f'"{next(given, its[1])}"', english) if wanted else english
    if wanted:  # a word of the sentence itself it took for lettering
        put = _TOO_MUCH.sub(lambda its: its[0] if its[1] in wanted else "", put)
    for one in {*wanted}:  # said twice, it is written twice
        first, mark, rest = put.partition(f'"{one}"')
        if wanted.count(one) == 1:
            put = first + mark + re.sub(rf',? *(?:(?:that )?(?:reads?|says?|saying|reading|with the words?),? )?"{re.escape(one)}"', "", rest)
    left = [*given]
    return put + "".join(f', with the words "{one}"' for one in left)


def _goes_round(plain: str) -> bool:
    said = re.findall(r"[a-z']+", plain.lower())
    fours = [tuple(said[at:at + 4]) for at in range(len(said) - 3)]
    clauses = [clause.strip().lower() for clause in plain.split(",") if len(clause.split()) > 1]
    return any(fours.count(four) > 2 for four in {*fours}) or len({*clauses}) < len(clauses)


def _counts(words: str, plain: str) -> bool:
    words, plain = (_BETWEEN_THOUSANDS.sub("", one) for one in (LETTERING.sub(" ", words), plain.lower()))
    said = {*re.findall(r"[a-z]+|\d+", plain)}
    return all(number in said or _is_said(int(number), said) for number in re.findall(r"\d+", words))


def _is_said(number: int, said: set[str]) -> bool:
    """80 is also the eighties and the 1980s, and 25 twenty-five."""
    if said & {str(number), *_COUNTED.get(str(number), ())}:
        return True
    if 20 < number < 100 and number % 10:
        return all(said & {*_COUNTED[str(part)]} for part in (number - number % 10, number % 10))
    if number >= 1900 and number % 10 == 0:
        return bool(number % 100) and _is_said(number % 100, said)
    return 10 < number < 100 and number % 10 == 0 and str(1900 + number) in said


_BETWEEN_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3})")
_SMALL = {"the", "with", "and", "from", "for", "its", "over", "under", "eyes", "hair", "people", "somebody", "who", "front", "behind", "beside", "next", "them", "background", "foreground"}
_ALIKE = {word: group[0] for group in map(str.split, (
    "small little tiny mini", "large big huge giant enormous gigantic massive", "fat chubby plump overweight", "old elderly ancient aged antique", "stairs staircase steps stairway", "dusk evening sunset twilight sunsets",
    "dawn daybreak sunrise morning", "fog mist misty foggy haze hazy", "sleeping asleep sleepy napping nap doze dozing snoring sleep slept", "wet soaked soaking drenched", "holding hold held carrying carries",
    "gazing gaze looking look looks staring stare stares watching watch watches", "sofa couch", "bicycle bike", "gift present", "picture painting drawing", "coat jacket", "forest woods", "sea ocean", "beach shore seaside", "alone lonely single",
    "shop store", "beautiful pretty", "happy cheerful joyful", "jumping leaping hopping", "lying lies lie laid", "sitting sits seated sit", "standing stands stood", "riding rides ride rode", "wearing wears dressed", "road street path", "kid child children", "photo photograph", "lamp light lights lantern", "stone rock", "exhausted tired weary",
)) for word in group}
_ALIKE |= {"raincoat": "slicker", "rainbow": "arch", "sunglasses": "shades", "sunflower": "helianthus", "sunflowers": "helianthus", "snowman": "frosty", "snowflakes": "flakes", "fireworks": "rockets", "firefighter": "rescuer", "fireplace": "hearth", "fireflies": "glowworms", "moonlight": "lunar", "starfish": "asteroid", "handbag": "purse"}
"""They begin like another word."""
_IS_ALSO = {"grandmother": "old woman", "grandma": "grandmother old woman", "grandfather": "old man", "grandpa": "grandfather old man", "mother": "woman", "father": "man", "lady": "woman", "guy": "man", "boy": "child", "girl": "child", "kitten": "cat small", "puppy": "dog small", "baby": "child"}


def _lost(known: Known, english: str, people: set[str]) -> Known:
    """Known words of which nothing arrived, and names that are not whole. A bookstore is a bookshop, and who sits is sitting."""
    also = " ".join(_IS_ALSO[word] for word in re.findall("[a-z]+", english.lower()) if word in _IS_ALSO)
    said = {word[:4] for word in _parts_of(f"{english} {also} {english.replace('-', ' ')}")}
    return [(word, its) for word, its in known if not is_absent(its) and not (its == "with the words" and '"' in english) and (its not in english if its in people else (parts := _parts_of(its)) and not {part[:4] for part in parts} & said or _day_missing(its, english))]


def _day_missing(its: str, english: str) -> bool:
    return bool(day := _DAY.search(its)) and day[0] not in english


_DAY = re.compile(r"\b[A-Z][a-z]+day\b")
_DENIED = re.compile(r"\b(?:no|not|never|without|lacking|nobody|none|empty|bare\w*|un\w+)\b|n't\b|less\b", re.I)
_GUESTS = {"penguin", "astronaut", "cat", "fox", "shiba", "puppy", "shrine", "maiden", "torii", "tofu", "sword", "umbrella", "keyboard", "qipao", "hanbok", "yukata", "library", "bamboo"}


def _strayed(known: Known, english: str) -> set[str]:
    """Things out of the examples that nobody asked for, and things that were said to be missing. A penguin likes to come along."""
    asked = {part[:4] for _, one in known if not is_absent(one) for part in _parts_of(one)}
    absent = {part[:4] for _, one in known if is_absent(one) for part in _parts_of(one.partition(" ")[2])} - asked
    unwanted = set() if _DENIED.search(english) else absent
    return {part for part in _parts_of(english) if part in _GUESTS and part[:4] not in asked | absent or part[:4] in unwanted}


def invented(words: str, english: str) -> list[str]:
    """Things in the English that no word of the sentence stands for. The encoder heard them wrong: it made a gun of `ガン見`. Where a word is not in our lists, the thing may well be that word."""
    if language(words) == "other" or unknown(words):
        return []
    asked = {part[:4] for its in [*(its for _, its in known_words(words)), of_one_sign(words)] for part in _parts_of(its)}
    found = []
    for word in re.findall("[a-z]+", LETTERING.sub(" ", english).lower()):
        thing = next((one for one in (word, word.removesuffix("s")) if one in things()), "")
        its = {part[:4] for part in _parts_of(f"{thing} {_IS_ALSO.get(thing, '')}")}
        if its and not its & asked and thing not in found:
            found.append(thing)
    return found


def unsure(words: str, english: str = "") -> list[str]:
    """What the English may have wrong: words of the sentence that are not in our lists, or things that the sentence does not speak of."""
    return unknown(words) or invented(words, english)[:3]


def _parts_of(english: str) -> set[str]:
    return {_stem(_ALIKE.get(word, word)) for word in {*re.findall(r"[a-z]{3,}", english.lower().replace("-", ""))} - _SMALL}


def _stem(word: str) -> str:
    """Sits and sitting, rides and riding."""
    return re.sub(r"(?<=[a-z]{3})(?:es|ed|s|e)$", "", re.sub(r"(?<=[a-z]{2})(?:([bdgmnpt])\1|(?<=[a-z]{3}))(?:ing|ed)$", r"\1", word))
