"""Which words, which seed and which picture to begin from each draft of a wall gets."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

MOST = 32
AROUND = (0.0, 0.1, -0.1)
PARTS = ("moment", "subject", "view", "light", "manner")
_NUMBER = re.compile(r"^\s*(?:[-*•]\s+|\(?\d{1,2}[.):、]\s*|\d{1,2}\s*[-–—]\s+)")
_FIVE = re.compile(r"^(.{0,24}?)\s*[\[【［]([^\[\]【】［］]+)[\]】］]\s*[:：,，]?\s*")
_BETWEEN = re.compile(r"\s*[/／|｜]\s*")
_LONGEST = 40


@dataclass(frozen=True)
class Line:
    words: str
    parts: tuple[str, ...] = ()
    """The five things that were chosen for it, in the order of `PARTS` and in the person's language."""


@dataclass(frozen=True)
class Draft:
    words: str
    seed: int
    begins: int | None = None
    """Which of the pictures it begins from, counted from 0."""
    denoise: float = 1.0


def read(words: str) -> list[Line]:
    """One picture on each line, with its five short words in brackets before it. Some AIs count the lines, leave some empty or forget the brackets, though asked not to."""
    found: list[Line] = []
    waiting: tuple[str, ...] = ()
    for line in words.splitlines():
        line = _NUMBER.sub("", line).strip()
        if not line or line.startswith("```"):
            continue
        line, parts = _without_five(line)
        parts = parts or waiting
        waiting = () if line else parts
        if line:
            found.append(Line(line, parts))
    return found


def lines(words: str) -> list[str]:
    return [line.words for line in read(words)]


def bracketed(line: Line) -> str:
    return f"[{' / '.join(line.parts)}] {line.words}" if line.parts else line.words


def _without_five(line: str) -> tuple[str, tuple[str, ...]]:
    its = _FIVE.match(line)
    said = _BETWEEN.split(its[2].strip()) if its else []
    if len(said) < 3:
        return line, ()
    return f"{its[1]} {line[its.end():]}".strip(), tuple(one[:_LONGEST] for one in said) if len(said) == len(PARTS) else ()


def drafts(words: str, count: int, seed: int, pictures: int = 0, denoise: float = 1.0) -> list[Draft]:
    """Fewer lines than pictures go round again, each time with another seed.

    With pictures to begin from, every line meets every picture before a pair comes back, and then with a little more or less denoise.
    """
    count = min(max(count, 1), MOST)
    said = lines(words)[:count] or [""]
    if not pictures:
        return [Draft(said[place % len(said)], seed + place) for place in range(count)]
    in_step = len(said) % pictures == 0
    pairs = pictures * (len(said) if len(said) < count else 1)
    return [
        Draft(said[place % len(said)], seed + place, (place + (place // len(said) if in_step else 0)) % pictures, round(min(max(denoise + AROUND[place // pairs % len(AROUND)], 0.05), 1), 2))
        for place in range(count)
    ]


def seen_otherwise(sentence: str) -> list[str]:
    """One sentence for a whole wall: every second draft has it as it stands, each one between them gets another view. A view the sentence already speaks of is left out."""
    said = sentence.lower()
    views = [view["words"] for view in _views() if not any(_stands_in(word, said) for word in view["unless"])]
    return [line for view in views for line in (sentence, f"{sentence}, {view}")] or [sentence]


def _stands_in(word: str, said: str) -> bool:
    return re.search(rf"\b{re.escape(word)}", said) is not None if word.isascii() else word in said


@lru_cache(maxsize=1)
def _views() -> list[dict[str, list[str]]]:
    return json.loads(Path(__file__).with_name("views.json").read_text(encoding="utf-8"))
