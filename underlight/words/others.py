"""A language we have no list of words for. The encoder says which one it is and is shown examples in it. In one we have none of, it writes a list of words itself, and only then the English."""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from functools import lru_cache
from pathlib import Path

_HEAD = "A translator puts ideas for pictures into plain English, word by word. Every person, animal, thing, place, colour and light is kept.\n\n"
_NOT_IN_LATIN = {"English", "Japanese", "Chinese", "Korean"}
"""What the encoder calls a text in Latin letters that is English, or the name of a figure."""
_GUESTS = {"watermelon", "moustache", "fireworks", "pigeons", "snores", "poster"}
"""Things out of the examples in the language itself. One is only believed when it is also there without them."""


def from_another(words: str, foreign: bool, ask: Callable[[str, int], str]) -> Iterator[str]:
    """Answers, the best way of asking first. The words themselves when they turn out to be English; `foreign` says that their letters already rule that out."""
    its = tongue(words, ask)
    if not foreign and (not its or its in _NOT_IN_LATIN):
        yield words
        return
    room, its = 24 + int(len(words) * 1.2), its or "Idea"
    held = ""
    if its in _shots()["same_in"]:
        held = _first_line(ask(_HEAD + "".join(f"Idea: {idea}\nEnglish: {english}\n\n" for idea, english in _in_its_own(its)) + f"Idea: {words}\nEnglish:", room))
        if not _GUESTS & {*re.findall("[a-z]+", held.lower())}:
            yield held
            held = ""
    begun = _HEAD + "".join(f"{language}: {idea}\nWords: {known}\nEnglish: {english}\n\n" for language, idea, known, english in _shots()["shots"]) + f"{its}: {words}\nWords:"
    known = _first_line(ask(begun, 40 + len(words) * 3))
    english = _first_line(ask(f"{begun} {known}\nEnglish:", room))
    if held and _GUESTS & {*re.findall("[a-z]+", f"{known} {english}".lower())}:
        yield held
    if not {*_shots()["guests"]} & {*re.findall("[a-z]+", english.lower())} - {*re.findall("[a-z]+", known.lower())}:
        yield english
    yield _first_line(ask(_HEAD + "".join(f"{language}: {idea}\nEnglish: {english}\n\n" for language, idea, _, english in _shots()["shots"]) + f"{its}: {words}\nEnglish:", room))


def _in_its_own(its: str) -> Iterator[tuple[str, str]]:
    for idea, english in zip(_shots()["same_in"][its], _shots()["in_english"]):
        sign = re.search("[\"«„](.+?)[\"»”“]", idea)
        yield idea, english.format(f'"{sign[1].strip()}"') if sign else english


def tongue(words: str, ask: Callable[[str, int], str]) -> str:
    """The name of the language in English."""
    said = re.match(r"[A-Z][a-z]+", _first_line(ask("".join(f"Words: {idea}\nLanguage: {its}\n\n" for idea, its in _shots()["tongues"]) + f"Words: {words}\nLanguage:", 4)))
    return said[0] if said else ""


def _first_line(answer: str) -> str:
    return answer.lstrip().split("\n")[0].strip()


@lru_cache(maxsize=1)
def _shots() -> dict[str, list]:
    return json.loads(Path(__file__).with_name("others.json").read_text(encoding="utf-8"))
