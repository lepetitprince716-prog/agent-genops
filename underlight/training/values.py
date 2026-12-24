"""Our words for what a training can be told, and what a person or an AI may set them to."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..hub import Trouble

_TUNES_ITSELF = ("prodigy", "automagic")


@dataclass(frozen=True)
class Word:
    """`plain` is the value that asks for nothing special: a trainer that lacks the word then lacks nothing. `ruler`: one of the few on the page.
    `step`: a whole number is rounded to it, any other is only turned by it."""

    name: str
    kind: Literal["whole", "number", "choice", "switch", "texts"]
    least: float = 0
    most: float = 0
    step: int = 0
    choices: tuple[str, ...] = ()
    plain: Any = None
    ruler: bool = False


WORDS = {name: Word(name, **{**known, "choices": tuple(known.get("choices", ()))}) for name, known in json.loads(Path(__file__).with_name("words_of_training.json").read_text(encoding="utf-8")).items()}


def checked(name: str, value: Any, optimizer: str = "") -> Any:
    word = WORDS.get(name)
    if word is None:
        raise Trouble("training_no_such_setting", given=name, known=", ".join(WORDS))
    if word.kind in ("whole", "number"):
        # An optimizer that finds its own pace is told 1 and scales it.
        most = 1 if name == "learning_rate" and optimizer in _TUNES_ITSELF else word.most
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not word.least <= value <= most:
            raise Trouble("training_setting_range", name=name, least=f"{word.least:g}", most=f"{most:g}", given=str(value)[:20])
        return round(value / (word.step or 1)) * (word.step or 1) if word.kind == "whole" else value
    fits = {"choice": value in word.choices, "switch": isinstance(value, bool), "texts": isinstance(value, list) and all(isinstance(text, str) and "=" in text for text in value)}[word.kind]
    if not fits:
        raise Trouble("training_setting_choice", name=name, known={"choice": ", ".join(word.choices), "switch": "true, false", "texts": '["name=value"]'}[word.kind], given=str(value)[:40])
    return value


def with_changes(shipped: dict[str, Any], mine: dict[str, Any], change: dict[str, Any]) -> dict[str, Any]:
    """The person's own values after a change. What is given back, by null or by the shipped value, is theirs no longer. Only alpha would move with their rank, so there the shipped value is one of their own."""
    optimizer = change.get("optimizer") or mine.get("optimizer") or shipped.get("optimizer", "")
    told = {name: None if value is None and name in WORDS else checked(name, value, optimizer) for name, value in change.items()}
    now = {name: value for name, value in {**mine, **told}.items() if value is not None}
    moved = now.get("rank", shipped.get("rank")) != shipped.get("rank")
    return {name: value for name, value in now.items() if value != shipped.get(name) or name == "alpha" and moved}


def together(shipped: dict[str, Any], mine: dict[str, Any], *eased: dict[str, Any]) -> dict[str, Any]:
    """What counts. Alpha keeps its share of the rank until somebody touches it. Prodigy finds the learning rate itself and is told 1: with the small one of another optimizer it learns nothing."""
    values = {**shipped, **mine}
    if "rank" in mine and "alpha" not in mine and shipped.get("rank") and "alpha" in shipped:
        share = mine["rank"] * shipped["alpha"] / shipped["rank"]
        values["alpha"] = int(share) if share == int(share) else share
    if mine.get("optimizer") == "prodigy" and "learning_rate" not in mine:
        values["learning_rate"] = 1
    for change in eased:
        values |= change
    return values
