"""What a card gets on the tour. It stands beside the card, in `tour.json`."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import shelf

CARDS = Path(shelf.__file__).resolve().parent
_HOLE = re.compile(r"\{(\w+)\}")


@dataclass(frozen=True)
class Given:
    """`brings` are pictures below `cards/`: the first lies on the sheet, a second on a sheet of its own, brought by the step `bring`.
    `first` are steps an AI does before the card, `make` is the order itself. A card that draws nothing has `do` instead.
    `page` is what a hand does on the page once the card is taken, up to and with its button."""

    brings: tuple[str, ...] = ()
    bring: str = "bring_picture"
    first: tuple[tuple[str, dict[str, Any]], ...] = ()
    make: dict[str, Any] = field(default_factory=dict)
    do: tuple[str, dict[str, Any]] | None = None
    page: tuple[list[Any], ...] = (["type", "#work #next"], ["press", "#work .key"])


def has(card: str) -> bool:
    """What an add-on or the person brought is not on the tour."""
    return (CARDS / card / "tour.json").is_file()


def of(card: str) -> Given:
    said = json.loads((CARDS / card / "tour.json").read_text(encoding="utf-8"))
    said |= {"brings": tuple(said.get("brings", ())), "first": tuple(map(tuple, said.get("first", ())))}
    if "page" in said:
        said["page"] = tuple(said["page"])
    if "do" in said:
        said["do"] = tuple(said["do"])
    return Given(**said)


def filled(value: Any, known: Mapping[str, str]) -> Any:
    """`{sheet}`, `{second}` and `{folder}` stand for what is only known on the way."""
    if isinstance(value, str):
        return _HOLE.sub(lambda hole: known[hole[1]], value)
    if isinstance(value, dict):
        return {name: filled(one, known) for name, one in value.items()}
    return [filled(one, known) for one in value] if isinstance(value, list) else value


def over(one: Mapping[str, Any], other: Mapping[str, Any]) -> dict[str, Any]:
    """`other` laid over `one`, settings by their names."""
    return {**one, **{name: over(one[name], value) if isinstance(value, dict) and isinstance(one.get(name), dict) else value for name, value in other.items()}}
