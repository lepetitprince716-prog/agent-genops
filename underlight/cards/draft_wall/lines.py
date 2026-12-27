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
_NUMBER = re.compile(r"^\s*(?:[-*•]\s+|[(（]?\d{1,2}[.．)）:：、]\s*|\d{1,2}\s*[-–—]\s+|(?:第\s*\d{1,2}\s*[张張枚幅行]|(?:line|picture|image|图|圖)\s*\d{1,2})\s*[.:：、)）-]\s*)", re.IGNORECASE)
_SQUARE, _ROUND = r"[\[【［](?P<five>[^\[\]【】［］]+)[\]】］]", r"[(（](?P<five>[^()（）]+)[)）]"
_BEFORE, _ALSO_BEFORE = (re.compile(rf"^(?P<lead>.{{0,24}}?)\s*{bracket}\s*[:：,，]?\s*") for bracket in (_SQUARE, _ROUND))
_BEHIND, _ALSO_BEHIND = (re.compile(rf"^(?P<lead>.+?)\s*{bracket}\s*$") for bracket in (_SQUARE, _ROUND))
_SLASH = re.compile(r"\s*[/／|｜]\s*")
_COMMA = re.compile(r"\s*[、,，]\s*")
_NEXT = re.compile(r"(?=[\[【［](?:[^\[\]【】［］/／|｜]*[/／|｜]){4}[^\[\]【】［］/／|｜]*[\]】］])")
_TALK = re.compile(r"^#{1,6}\s|[:：?？]$")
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
    """One picture on each line, with its five short words in brackets before it. Some AIs count the lines, leave some empty, put a title or a greeting between them,
    run them together or forget the brackets, though asked not to."""
    found: list[Line] = []
    waiting: tuple[str, ...] = ()
    for line in _apart(words):
        line = _NUMBER.sub("", line.replace("**", "")).strip()
        if not line or line.startswith("```"):
            continue
        line, parts = _without_five(line)
        parts = parts or waiting
        waiting = () if line else parts
        if line:
            found.append(Line(line, parts))
    return _without_talk(found) or found


def _without_talk(found: list[Line]) -> list[Line]:
    """Without titles, questions and what a chat says before and after its lines. That is known by being much shorter than they are, where most of them have their five words."""
    said = [line for line in found if line.parts or not _TALK.search(line.words)]
    whole = [len(line.words) for line in said if line.parts]
    if len(whole) * 2 < len(said) or not whole:
        return said
    short = sum(whole) / len(whole) / 2
    for end in (0, -1):
        while said and not said[end].parts and len(said[end].words) < short:
            said.pop(end)
    return said


def _apart(words: str) -> list[str]:
    """A chat may show many lines as one paragraph, and copied from there they are one."""
    return [piece for line in words.splitlines() for piece in (_run_together(line) or [line])]


def _run_together(line: str) -> list[str]:
    first, *others = _NEXT.split(line)
    return [first + others[0], *others[1:]] if len(others) > 1 else []


def lines(words: str) -> list[str]:
    return [line.words for line in read(words)]


def bracketed(line: Line) -> str:
    return f"[{' / '.join(line.parts)}] {line.words}" if line.parts else line.words


def _without_five(line: str) -> tuple[str, tuple[str, ...]]:
    """The bracket is known by its slashes. One of commas counts only where it holds exactly five in front of the line, because a prompt has such brackets of its own."""
    its = _BEFORE.match(line)
    said = _SLASH.split(its["five"].strip()) if its else []
    if len(said) >= 3:
        return f"{its['lead']} {line[its.end():]}".strip(), _five(said)
    listed = _COMMA.split(its["five"].strip()) if its and not its["lead"] else []
    if len(listed) == len(PARTS):
        return line[its.end():].strip(), _five(listed)
    for form in (_ALSO_BEFORE, _BEHIND, _ALSO_BEHIND):
        its = form.match(line)
        said = _SLASH.split(its["five"].strip()) if its else []
        if len(said) == len(PARTS):
            return f"{its['lead']} {line[its.end():]}".strip(), _five(said)
    return line, ()


def _five(said: list[str]) -> tuple[str, ...]:
    """With four of them nobody knows which is missing. They are still the words the person reads and touches."""
    return (*(one[:_LONGEST] for one in said), *[""] * (len(PARTS) - len(said))) if len(said) in (len(PARTS) - 1, len(PARTS)) else ()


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


def seen_otherwise(sentence: str, others: int = 2) -> list[str]:
    """One sentence for a whole wall: of every four drafts so many `others` get another view, the rest have it as it stands. A view the sentence already speaks of is left out."""
    said = sentence.lower()
    views = [view["words"] for view in _views() if not any(_stands_in(word, said) for word in view["unless"])]
    seen = [f"{sentence.rstrip(' .')}, {view}" for view in views]
    if not seen or not others:
        return [sentence]
    if others == 2:
        return [line for one in seen for line in (sentence, one)]
    return [line for start in range(0, len(seen), others) for line in (*[sentence] * (4 - others), *(seen[(start + place) % len(seen)] for place in range(others)))]


def _stands_in(word: str, said: str) -> bool:
    return re.search(rf"\b{re.escape(word)}", said) is not None if word.isascii() else word in said


@lru_cache(maxsize=1)
def _views() -> list[dict[str, list[str]]]:
    return json.loads(Path(__file__).with_name("views.json").read_text(encoding="utf-8"))
