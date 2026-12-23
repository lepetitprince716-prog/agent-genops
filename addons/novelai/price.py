"""What a picture costs, before it is asked for. The service quotes no price to programs, so this is the arithmetic of its own page, and it is
held against what a picture really took: `learn` keeps what it was dearer, and the next price is told with that. It is never told lower."""
from __future__ import annotations

import json
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from typing import Any

RULES = json.loads(Path(__file__).with_name("prices.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Account:
    """What the service said about the person's plan. `allowance` is what is left of the free pictures in percent, None where they are not counted."""

    tier: int = 0
    active: bool = False
    anlas: int = 0
    allowance: int | None = None
    used_up: bool = False
    at: str = ""


@dataclass(frozen=True)
class Learnt:
    """The last picture with a model: how many times the calculated price it took, and whether one that should have been free was not."""

    times: float = 1
    paid_free: bool = False


def quote(model: str, width: int, height: int, steps: int, account: Account, learnt: Learnt = Learnt()) -> int:
    if _is_free(model, width, height, steps, account) and not learnt.paid_free:
        return 0
    return ceil(_reckoned(model, width, height, steps) * learnt.times)


def learn(model: str, width: int, height: int, steps: int, account: Account, took: int) -> Learnt:
    if _is_free(model, width, height, steps, account):
        return Learnt(paid_free=took > 0)
    return Learnt(times=max(took / _reckoned(model, width, height, steps), 1))


def _reckoned(model: str, width: int, height: int, steps: int) -> int:
    pixels = width * height
    base = ceil(RULES["a_pixel"] * pixels + RULES["a_pixel_and_step"] * pixels * steps)
    return max(ceil(base * next((times for name, times in RULES["times"].items() if model.startswith(name)), 1)), RULES["least"])


def _is_free(model: str, width: int, height: int, steps: int, account: Account) -> bool:
    free: dict[str, Any] = RULES["free"]
    fits = account.active and account.tier == free["tier"] and width * height <= free["pixels"] and steps <= free["steps"]
    return fits and not (account.used_up and model.startswith(free["from_an_allowance"]))
