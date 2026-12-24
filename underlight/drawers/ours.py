"""Files that were fetched from our list. What the list says of them was tried; most of them say nothing themselves."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..hub import Call, texts
from ..models import catalogue
from .facts import Facts, noted
from .files import File
from .search import plain

_NAMED = re.compile(r"control[-_ ]?net|ip[-_ ]?adapter|ref(?:erence)?[-_ ]?adapter", re.I)
"""What the maker of a file calls it, when it helps a model to see a picture or a pose. No style goes by these names."""


def told(file: File, facts: Facts) -> Facts:
    """The facts with the words and the strength our list has for a style. A note beside the file goes before it."""
    if file.kind != "style":
        return facts
    style = style_of(file)
    if style is None:
        return replace(facts, helper=True) if _listed(file) or _NAMED.search(file.path.stem) else facts
    said = noted(file)
    ours = {"triggers": tuple(filter(None, (style["words"],))), "strength": style["strength"]}
    return replace(facts, **{name: value for name, value in ours.items() if name not in said}, **({} if "triggers" in said else {"triggers_sure": True}))


def id_of(file: File) -> str:
    """The model or the style of our list this file is, by its id there."""
    return _entry(file).get("id", "")


def named(file: File) -> str:
    """The name its maker gave it, as our list has it."""
    return _entry(file).get("name", "")


def _entry(file: File) -> dict[str, Any]:
    return (model_of(file) if file.kind == "base" else style_of(file)) or {}


def model_of(file: File) -> dict[str, Any] | None:
    """The model of our list this file belongs to. One that only draws goes before one that has it for something else as well."""
    its = _listed(file)
    return min((one for one in catalogue()["bundles"].values() if its in one["files"]), key=lambda one: "family" not in one, default=None) if its else None


def style_of(file: File) -> dict[str, Any] | None:
    """The style of our list this file is, or which only its words are."""
    its = _listed(file)
    return next((style for style in catalogue()["styles"].values() if its in style["files"]), None) if its else catalogue()["styles"].get(file.id)


def good_for(call: Call, file: File) -> str:
    """What stands below the name of a style. One that is only words has this as its name."""
    style = style_of(file)
    return call.say(f"models.for.{style['id']}") if style and style["files"] else ""


def names(style: dict[str, Any]) -> list[str]:
    """Everything somebody may call it, in every language."""
    return [style["id"], *filter(None, [style.get("name")]), *dict.fromkeys(texts.say(language, f"models.for.{style['id']}") for language in texts.LANGUAGES)]


def name_of(file: str) -> str:
    """The name of a style by its file alone, for one that is gone or cannot be looked at. Empty for a file of the person's own."""
    for style, known in _files():
        if _stem(known["name"]) == _stem(file):
            return style["name"]
    return ""


def files_called(word: str) -> list[str]:
    """The files of the styles that have this word in one of their names. Pictures remember only the file."""
    return [Path(known["name"]).stem for style, known in _files() if any(word in plain(name) for name in names(style))]


def _files() -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    return ((style, catalogue()["files"][file]) for style in catalogue()["styles"].values() for file in style["files"])


def _stem(file: str) -> str:
    return re.split(r"[\\/]", file)[-1].casefold().removesuffix(".safetensors")


@lru_cache(4096)
def _listed(file: File) -> str | None:
    """By name and size: a file of the person's own may have the name."""
    name = file.path.name.casefold()
    return next((id for id, one in catalogue()["files"].items() if one["bytes"] == file.size and one["name"].casefold() == name), None)
