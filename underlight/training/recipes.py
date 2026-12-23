from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from ..hub import Trouble
from . import values
from .state import Aim

HERE = Path(__file__).with_name("recipes")
# A card sold as 8 GB reports a little less.
_CARD_GB = 0.92 * 1024


@lru_cache(maxsize=None)
def bases() -> dict[str, dict[str, Any]]:
    """What is known of each base, whoever trains it: its files by role, the bundle that brings them, its terms, and what draws with it."""
    return json.loads(Path(__file__).with_name("bases.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Recipe:
    """One file of `recipes/`, with what `bases.json` says of its base. `values` are in our words, so nothing here knows a trainer.

    `cards` holds what a card of that size changes. `ladder` is what is given up, one thing after the other, when the memory of the card does not do.
    `own` is what one trainer needs besides: `values` in our words and `keys` in its own.
    `shows` is how the trainer draws a test picture on the way, for the card sizes that name its `shows` side in pixels.
    """

    id: str
    version: int
    aim: Aim
    base: str
    state: Literal["trial", "proven"]
    source: str
    licence: str
    bundle: str
    files: dict[str, str]
    draws_with: dict[str, str]
    words: dict[str, str]
    pictures: dict[str, int]
    most_steps: int
    strength: float
    values: dict[str, Any]
    cards: dict[str, dict[str, Any]]
    ladder: list[dict[str, Any]] = field(default_factory=list)
    own: dict[str, dict[str, Any]] = field(default_factory=dict)
    shows: dict[str, Any] = field(default_factory=dict)

    @property
    def smallest_card(self) -> int:
        return min(map(int, self.cards))

    def card(self, megabytes: float) -> int:
        """The largest card size of the recipe that this card reaches, 0 when it is too small."""
        return max((int(size) for size in self.cards if megabytes >= int(size) * _CARD_GB), default=0)

    def shipped(self, size: int, trainer: str = "") -> dict[str, Any]:
        """The values as they come, for this size of card and this trainer."""
        for_card = self.cards.get(str(size)) or self.cards[str(self.smallest_card)]
        return {**self.values, **{name: value for name, value in for_card.items() if name in values.WORDS}, **self.own.get(trainer, {}).get("values", {})}

    def keys(self, trainer: str) -> dict[str, Any]:
        return self.own.get(trainer, {}).get("keys", {})

    def steps(self, pictures: int, told: dict[str, Any] | None = None) -> tuple[int, int]:
        """How many steps for this many pictures, and after how many to keep a version."""
        told = told or self.values
        parts = max(1, round(told["looks"] / told["save_after_looks"]))
        apart = max(1, math.ceil(min(told["looks"] * look(pictures, told), self.most_steps) / parts))
        return apart * parts, apart

    def trigger(self, word: str) -> str:
        return self.words["trigger"].format(word=word)

    def told(self) -> dict[str, Any]:
        return asdict(self)


def look(pictures: int, told: dict[str, Any]) -> float:
    """How many steps it takes to look at every picture once."""
    return pictures / (told.get("batch", 1) * told.get("gather", 1))


@lru_cache(maxsize=None)
def recipes() -> dict[str, Recipe]:
    told = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(HERE.glob("*.json"))]
    known = {"licence", "bundle", "files", "draws_with"}
    return {one["id"]: Recipe(**{**{name: value for name, value in bases()[one["base"]].items() if name in known}, **one}) for one in told}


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
