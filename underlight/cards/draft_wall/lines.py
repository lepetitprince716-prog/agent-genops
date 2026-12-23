"""Which words, which seed and which picture to begin from each draft of a wall gets."""
from __future__ import annotations

import re
from dataclasses import dataclass

MOST = 32
AROUND = (0.0, 0.1, -0.1)
_NUMBER = re.compile(r"^\s*(?:[-*•]\s+|\(?\d{1,2}[.):、]\s*|\d{1,2}\s*[-–—]\s+)")


@dataclass(frozen=True)
class Draft:
    words: str
    seed: int
    begins: int | None = None
    """Which of the pictures it begins from, counted from 0."""
    denoise: float = 1.0


def lines(words: str) -> list[str]:
    """One picture on each line. Some AIs count them or leave lines empty, though asked not to."""
    return [line for line in (_NUMBER.sub("", line).strip() for line in words.splitlines()) if line and not line.startswith("```")]


def drafts(words: str, count: int, seed: int, pictures: int = 0, denoise: float = 1.0) -> list[Draft]:
    """More lines than asked for are all drawn. Fewer go round again, each time with another seed.

    With pictures to begin from, every line meets every picture before a pair comes back, and then with a little more or less denoise.
    """
    said = lines(words)[:MOST] or [""]
    count = min(max(count, len(said)), MOST)
    if not pictures:
        return [Draft(said[place % len(said)], seed + place) for place in range(count)]
    in_step = len(said) % pictures == 0
    pairs = pictures * (len(said) if len(said) < count else 1)
    return [
        Draft(said[place % len(said)], seed + place, (place + (place // len(said) if in_step else 0)) % pictures, round(min(max(denoise + AROUND[place // pairs % len(AROUND)], 0.05), 1), 2))
        for place in range(count)
    ]
