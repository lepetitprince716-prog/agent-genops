from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from ..hub import Trouble
from .state import Aim

HERE = Path(__file__).with_name("recipes")
# A card sold as 8 GB reports a little less.
_CARD_GB = 0.92 * 1024


@dataclass(frozen=True)
class Recipe:
    """One file of `recipes/`. `settings` and `data` go to the trainer in its own words, so nothing here knows a model by name.

    `shows` is how the trainer draws a test picture on the way, for the card sizes that name its `shows` side in pixels.
    """

    id: str
    version: int
    aim: Aim
    base: str
    state: Literal["trial", "proven"]
    source: str
    licence: str
    trainer: str
    program: str
    bundle: str
    files: dict[str, str]
    draws_with: dict[str, str]
    words: dict[str, str]
    pictures: dict[str, int]
    looks: int
    save_after_looks: int
    together: int
    gather: int
    most_steps: int
    strength: float
    cards: dict[str, dict[str, Any]]
    settings: dict[str, Any]
    data: dict[str, Any]
    shows: dict[str, Any] = field(default_factory=dict)

    @property
    def smallest_card(self) -> int:
        return min(map(int, self.cards))

    def card(self, megabytes: float) -> int:
        """The largest card size of the recipe that this card reaches, 0 when it is too small."""
        return max((int(size) for size in self.cards if megabytes >= int(size) * _CARD_GB), default=0)

    def steps(self, pictures: int) -> tuple[int, int]:
        """How many steps for this many pictures, and after how many to keep a version."""
        each = pictures / (self.together * self.gather)
        parts = max(1, round(self.looks / self.save_after_looks))
        apart = max(1, math.ceil(min(self.looks * each, self.most_steps) / parts))
        return apart * parts, apart

    def trigger(self, word: str) -> str:
        return self.words["trigger"].format(word=word)

    def told(self) -> dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=None)
def recipes() -> dict[str, Recipe]:
    found = [Recipe(**json.loads(path.read_text(encoding="utf-8"))) for path in sorted(HERE.glob("*.json"))]
    return {recipe.id: recipe for recipe in found}


def choose(aim: Aim, base: str, megabytes: float) -> Recipe:
    """The recipe for this aim and base on this card. Without a base, the first that fits."""
    fitting = [recipe for recipe in recipes().values() if recipe.aim == aim]
    named = [recipe for recipe in fitting if base in ("", recipe.base)]
    if not named:
        raise Trouble("training_no_recipe", given=base, aim=aim, known=", ".join(recipe.base for recipe in fitting))
    for recipe in named:
        if recipe.card(megabytes):
            return recipe
    smallest = min(named, key=lambda recipe: recipe.smallest_card)
    raise Trouble("training_card_too_small", base=smallest.base, needs=smallest.smallest_card, has=round(megabytes / 1024))
