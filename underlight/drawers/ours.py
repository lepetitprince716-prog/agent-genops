"""Files that were fetched from our list. What the list says of them was tried; most of them say nothing themselves."""
from __future__ import annotations

from dataclasses import replace

from ..models import catalogue
from .facts import Facts, noted
from .files import File


def told(file: File, facts: Facts) -> Facts:
    """The facts with the words and the strength of our list. A note beside the file goes before it."""
    style = _style(file) if file.kind == "style" else None
    if style is None:
        return facts
    said = noted(file)
    ours = {"triggers": tuple(filter(None, (style["words"],))), "strength": style["strength"]}
    return replace(facts, **{name: value for name, value in ours.items() if name not in said}, **({} if "triggers" in said else {"triggers_sure": True}))


def _style(file: File) -> dict | None:
    """By name and size: a file of the person's own may have the name."""
    known, name = catalogue(), file.path.name.casefold()
    its = next((id for id, one in known["files"].items() if one["bytes"] == file.size and one["name"].casefold() == name), None)
    return next((style for style in known["styles"].values() if its in style["files"]), None) if its else None
