"""What a picture wears besides the settings of its card: styles, and another base model of the same kind. The drawers say how."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from ..hub import Call
from .dials import Dial

if TYPE_CHECKING:
    from .shelf import Choice

NAMES = ("styles", "base")
STRENGTH = Dial("strength", -2, 2, 0.01)
Worn = dict[str, Any]
Graph = dict[str, Any]


class Wardrobe(Protocol):
    def fitted(self, call: Call, choice: Choice, worn: Worn, given: dict[str, Any]) -> Worn:
        """Find the files and check that they fit. `given` draws the same picture again, for a repair."""

    def said(self, call: Call, words: str, worn: Worn, sheet: str) -> str:
        """The words with those that a style waits for, and without those of a style that was taken off on this sheet."""

    def put_on(self, graph: Graph, worn: Worn) -> Graph:
        """The graph with its loaders in place."""


_wardrobe: Wardrobe | None = None


def bring(wardrobe: Wardrobe) -> None:
    global _wardrobe
    _wardrobe = wardrobe


def worn(settings: dict[str, Any]) -> Worn:
    return {name: settings[name] for name in NAMES if settings.get(name)} if _wardrobe else {}


def fitted(call: Call, choice: Choice, settings: dict[str, Any], given: dict[str, Any]) -> Worn:
    has = worn(settings)
    return _wardrobe.fitted(call, choice, has, given) if _wardrobe and has else {}


def said(call: Call, words: str, settings: dict[str, Any], sheet: str) -> str:
    return _wardrobe.said(call, words, worn(settings), sheet) if _wardrobe else words


def put_on(graph: Graph, settings: dict[str, Any]) -> Graph:
    has = worn(settings)
    return _wardrobe.put_on(graph, has) if _wardrobe and has else graph
