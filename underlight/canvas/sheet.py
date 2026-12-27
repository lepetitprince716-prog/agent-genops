from __future__ import annotations

import uuid
from typing import Any

from . import definitions as known
from .fold import SPACE, Say, fold
from .reading import Reading
from .recipe import FORMAT, read, split

MARK = "underlight"


def sheet(graph: dict[str, Any], definitions: dict[str, Any], say: Say, shown: dict[str, str] | None = None) -> dict[str, Any]:
    """The graph as the document `app.loadGraphData` takes, laid out as its `_sheet` says.

    The recipe and its words travel in `extra.underlight`, so that another computer can lay the sheet again.
    """
    nodes, recipe = split(graph)
    defs, said = known.of(definitions, nodes), {}

    def speak(key: str) -> str:
        said[key] = say(key)
        return said[key]

    id = str(uuid.uuid5(SPACE, repr((sorted(nodes.items()), recipe, shown))))
    document, parts = fold(nodes, read(nodes, recipe), defs, speak, id)
    mark = {"format": FORMAT, "recipe": recipe, "parts": parts, "said": said, "wiring": Reading(document, defs).wiring()}
    document["extra"][MARK] = {**mark, **({"shown": shown} if shown else {})}
    return document
