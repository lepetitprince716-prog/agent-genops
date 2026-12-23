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
        # Looks that were counted from steps are not exact in the last digits.
        apart = max(1, math.ceil(min(told["looks"] * look(pictures, told), self.most_steps) / parts - 1e-6))
        return apart * parts, apart

    def in_looks(self, steps: int, pictures: int, told: dict[str, Any], save_every: int = 0) -> dict[str, float]:
        """Exactly so many steps, said in looks. Without `save_every` the gap between two versions moves to the nearest that divides them."""
        each = look(pictures, told)
        least, most = math.ceil(values.WORDS["looks"].least * each), int(min(self.most_steps, values.WORDS["looks"].most * each))
        for name, given, low, high in (("steps", steps, least, most), *([("save_every", save_every, 1, most)] if save_every else [])):
            if isinstance(given, bool) or not isinstance(given, (int, float)) or not low <= given <= high:
                raise Trouble("training_setting_range", name=name, least=str(low), most=str(high), given=str(given)[:20])
        gap = values.WORDS["save_after_looks"]
        wanted = steps / (save_every or told["save_after_looks"] * each)
        near = [parts for parts in range(1, round(2 * wanted) + 1) if steps % parts == 0 and wanted / 1.7 <= parts <= wanted * 1.7]
        parts = max(1, round(wanted)) if save_every or not near else min(near, key=lambda parts: abs(math.log(parts / wanted)))
        return {"looks": shortened(steps / each, each), "save_after_looks": min(gap.most, max(gap.least, shortened(steps / parts / each, each)))}

    def trigger(self, word: str) -> str:
        return self.words["trigger"].format(word=word)

    def told(self) -> dict[str, Any]:
        return asdict(self)


def look(pictures: int, told: dict[str, Any]) -> float:
    """How many steps it takes to look at every picture once."""
    return pictures / (told.get("batch", 1) * told.get("gather", 1))


def shortened(looks: float, each: float) -> float:
    """As few digits as still come to the same step."""
    fine = 10 ** max(2, math.ceil(math.log10(each)))
    looks = math.floor(looks * fine + 1e-6) / fine
    return int(looks) if looks.is_integer() else looks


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
