"""What a picture wears besides the settings of its card: styles, another base model of the same kind, pictures it begins from, and what disturbs its words. The drawers say how it wears the first two."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, Protocol

from ..hub import Call
from . import beginning, varying
from .dials import Dial

if TYPE_CHECKING:
    from .shelf import Choice

_WARDROBE = ("styles", "base")
NAMES = (*_WARDROBE, beginning.NAME, varying.NAME)
STRENGTH = Dial("strength", -2, 2, 0.01)
"""What ComfyUI takes. What is worth turning is `Choice.strength`."""
Worn = dict[str, Any]
Graph = dict[str, Any]


class Wardrobe(Protocol):
    def fitted(self, call: Call, choice: Choice, worn: Worn, given: dict[str, Any]) -> Worn:
        """Find the files and check that they fit. `given` draws the same picture again, for a repair."""

    def said(self, call: Call, words: str, worn: Worn, sheet: str) -> str:
        """The words with those that a style waits for, and without those of a style that was taken off on this sheet."""

    def put_on(self, graph: Graph, worn: Worn) -> Graph:
        """The graph with its loaders in place."""

    def known(self, call: Call, style: str) -> tuple[str, float | None]:
        """What people call this style, and the strength its maker names."""

    def is_here(self, call: Call, kind: Literal["style", "base"], name: str) -> bool:
        """Whether this file is on the computer."""


_wardrobe: Wardrobe | None = None


def bring(wardrobe: Wardrobe) -> None:
    global _wardrobe
    _wardrobe = wardrobe


def worn(settings: dict[str, Any]) -> Worn:
    return {name: settings[name] for name in NAMES if settings.get(name) and (_wardrobe or name not in _WARDROBE)}


def fitted(call: Call, choice: Choice, settings: dict[str, Any], given: dict[str, Any]) -> Worn:
    has = _hung(settings)
    return _wardrobe.fitted(call, choice, has, given) if _wardrobe and has else {}


def said(call: Call, words: str, settings: dict[str, Any], sheet: str) -> str:
    return _wardrobe.said(call, words, _hung(settings), sheet) if _wardrobe else words


def known(call: Call, style: str) -> tuple[str, float | None]:
    return _wardrobe.known(call, style) if _wardrobe else (style, None)


def is_here(call: Call, kind: Literal["style", "base"], name: str) -> bool:
    return not _wardrobe or _wardrobe.is_here(call, kind, name)


def put_on(graph: Graph, settings: dict[str, Any]) -> Graph:
    has = _hung(settings)
    graph = _wardrobe.put_on(graph, has) if _wardrobe and has else graph
    graph = beginning.put_on(graph, settings[beginning.NAME]) if settings.get(beginning.NAME) else graph
    return varying.put_on(graph, settings[varying.NAME], settings.get("seed") or 0) if settings.get(varying.NAME) else graph


def _hung(settings: dict[str, Any]) -> Worn:
    """What the drawers know how to put on."""
    return {name: value for name, value in worn(settings).items() if name in _WARDROBE}
