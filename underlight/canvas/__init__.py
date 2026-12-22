from __future__ import annotations

from typing import Any

from . import definitions as known
from .fold import Say, fold
from .recipe import RecipeError, read, split

__all__ = ["RecipeError", "sheet"]


def sheet(graph: dict[str, Any], definitions: dict[str, Any], say: Say, shown: dict[str, str] | None = None) -> dict[str, Any]:
    """The graph as the document `app.loadGraphData` takes, laid out as its `_sheet` says."""
    nodes, recipe = split(graph)
    document, parts = fold(nodes, read(nodes, recipe), known.of(definitions, nodes), say, seal=str(shown or ""))
    document["extra"]["underlight"] = {"format": 1, "recipe": recipe, "parts": parts}
    if shown:
        document["extra"]["underlight"]["shown"] = shown
    return document
