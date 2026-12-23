from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

FORMAT = 1


class RecipeError(ValueError):
    """The recipe and its graph do not fit together. Whoever wrote the card has to change it."""


@dataclass(frozen=True)
class Control:
    """One thing a person can change on a card. `to` lists every `part.input` it drives."""

    name: str
    label: str
    to: tuple[str, ...]


@dataclass(frozen=True)
class Card:
    id: str
    parts: tuple[str, ...]
    title: str = ""
    at: tuple[float, float] | None = None
    size: tuple[float, float] | None = None
    show: tuple[Control, ...] = ()
    names: dict[str, str] = field(default_factory=dict)
    picture: bool = False
    fold: bool = False
    inside: tuple[Card, ...] = ()
    path: tuple[str, ...] = ()


@dataclass(frozen=True)
class Recipe:
    cards: tuple[Card, ...]
    steps: dict[str, str] = field(default_factory=dict)

    def every(self) -> list[Card]:
        """The cards of all levels, each before the ones inside it."""
        return _with_inner(self.cards)


def text_of(card: str, label: str) -> str:
    """The key of a label's words. A dial is called the same on every card."""
    return f"cards.{label}" if label.startswith("dial.") else f"card.{card}.{label}"


def split(graph: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The nodes ComfyUI runs, and the `_sheet` entry beside them."""
    return {name: node for name, node in graph.items() if name != "_sheet"}, graph.get("_sheet") or {}


def read(nodes: dict[str, Any], sheet: dict[str, Any]) -> Recipe:
    if sheet.get("format", FORMAT) != FORMAT:
        raise RecipeError(f"format {sheet['format']} is newer than this pack, which knows {FORMAT}")
    bind = sheet.get("bind", {})
    cards = tuple(_card(name, given, nodes, bind) for name, given in (sheet.get("cards") or _usual(nodes, bind)).items())
    recipe = Recipe(cards, dict(sheet.get("steps", {})))
    for level in (cards, *(card.inside for card in recipe.every())):
        named = [part for card in level for part in card.parts]
        twice = sorted({part for part in named if named.count(part) > 1})
        if twice:
            raise RecipeError(f"on two cards: {', '.join(twice)}")
    return recipe


def _with_inner(cards: tuple[Card, ...]) -> list[Card]:
    return [each for card in cards for each in (card, *_with_inner(card.inside))]


def _card(name: str, given: dict[str, Any], nodes: dict[str, Any], bind: dict[str, list[str]], above: tuple[str, ...] = ()) -> Card:
    path = (*above, name)
    inside = tuple(_card(each, inner, nodes, bind, path) for each, inner in given.get("inside", {}).items())
    parts = tuple(dict.fromkeys([*given.get("parts", ()), *(part for card in inside for part in card.parts)]))
    unknown = [part for part in parts if part not in nodes]
    if unknown or not parts:
        raise RecipeError(f"card {name}: no such part: {', '.join(unknown)}" if unknown else f"card {name} has no parts")
    show = []
    for item in given.get("show", ()):
        control = item["control"]
        to = tuple(item.get("to") or bind.get(control, ()))
        if not to:
            raise RecipeError(f"card {name}: nothing says where {control} goes")
        outside = [place for place in to if place.rsplit(".", 1)[0] not in parts]
        if outside:
            raise RecipeError(f"card {name}: {control} drives {', '.join(outside)}, which is on another card")
        show.append(Control(control, item.get("label", control), to))
    return Card(
        name, parts, given.get("title", name), _pair(given.get("at")), _pair(given.get("size")), tuple(show),
        dict(given.get("names", {})), bool(given.get("picture")), bool(given.get("fold")), inside, path,
    )


def _pair(value: Any) -> tuple[float, float] | None:
    return (value[0], value[1]) if value else None


def _usual(nodes: dict[str, Any], bind: dict[str, list[str]]) -> dict[str, Any]:
    """Cards for a graph that comes without any: what goes in, the work, what comes out."""
    feeds = {value[0] for node in nodes.values() for value in node["inputs"].values() if is_link(value)}
    ends = [name for name in nodes if name not in feeds]
    asks = [name for name, node in nodes.items() if name in feeds and node["class_type"].startswith("Load") and "image" in node["inputs"]]
    work = [name for name in nodes if name not in ends and name not in asks]
    cards: dict[str, Any] = {f"input {name}": {"parts": [name], "title": ""} for name in asks}
    if work:
        reached = {control: places for control, places in bind.items() if all(place.rsplit(".", 1)[0] in work for place in places)}
        cards["work"] = {"parts": work, "title": "", "show": [{"control": control} for control in reached]}
    return {**cards, **{f"end {name}": {"parts": [name], "title": "", "picture": True} for name in ends}}


def is_link(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str) and isinstance(value[1], int)
