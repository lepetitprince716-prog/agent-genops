"""Files that were fetched from our list. What the list says of them was tried; most of them say nothing themselves."""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from typing import Any

from ..models import catalogue
from .facts import Facts, noted
from .files import File

_NAMED = re.compile(r"control[-_ ]?net|ip[-_ ]?adapter|ref(?:erence)?[-_ ]?adapter", re.I)
"""What the maker of a file calls it, when it helps a model to see a picture or a pose. No style goes by these names."""


def told(file: File, facts: Facts) -> Facts:
    """The facts with the words and the strength of our list, and for a base model its name there. A note beside the file goes before it."""
    if file.kind != "style":
        its = model_of(file)
        return replace(facts, title=its["name"]) if its and "title" not in noted(file) else facts
    its = _listed(file)
    style = next((style for style in catalogue()["styles"].values() if its in style["files"]), None) if its else None
    if style is None:
        return replace(facts, helper=True) if its or _NAMED.search(file.path.stem) else facts
    said = noted(file)
    ours = {"triggers": tuple(filter(None, (style["words"],))), "strength": style["strength"]}
    return replace(facts, **{name: value for name, value in ours.items() if name not in said}, **({} if "triggers" in said else {"triggers_sure": True}))


def id_of(file: File) -> str:
    """The model or the style of our list this file is, by its id there."""
    if file.kind == "base":
        return (model_of(file) or {}).get("id", "")
    its = _listed(file)
    return next((id for id, style in catalogue()["styles"].items() if its in style["files"]), "") if its else ""


def model_of(file: File) -> dict[str, Any] | None:
    """The model of our list this file belongs to. One that only draws goes before one that has it for something else as well."""
    its = _listed(file)
    return min((one for one in catalogue()["bundles"].values() if its in one["files"]), key=lambda one: "family" not in one, default=None) if its else None


@lru_cache(4096)
def _listed(file: File) -> str | None:
    """By name and size: a file of the person's own may have the name."""
    name = file.path.name.casefold()
    return next((id for id, one in catalogue()["files"].items() if one["bytes"] == file.size and one["name"].casefold() == name), None)
