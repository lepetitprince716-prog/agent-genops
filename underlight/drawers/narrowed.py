"""The person's pictures by the base model and the LoRAs they were made with."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from ..cards import shelf
from ..hub import Call
from . import own
from .gallery import gallery
from .hand import painter
from .library import library
from .memory import Memory
from .on_sheets import known_files


def made_with(call: Call) -> dict[str, tuple[str, frozenset[str]]]:
    """For each picture file its base model and its LoRAs, by the plain names of their files."""
    inside, sheets = gallery(call).memories(), known_files(call)
    return {file: _by(_joined(sheets.get(file), known)) for file, known in inside.items()}


def told(call: Call) -> dict[str, list[dict[str, Any]]]:
    """What the pictures were made with, the most used first."""
    all_ = made_with(call).values()
    return {"models": _named(call, "base", (base for base, _ in all_ if base)), "styles": _named(call, "style", (style for _, styles in all_ for style in styles))}


def _joined(sheet: Memory | None, inside: Memory) -> Memory:
    return replace(sheet, base=sheet.base or inside.base, styles=sheet.styles or inside.styles) if sheet else inside


def _by(known: Memory) -> tuple[str, frozenset[str]]:
    card = shelf.cards().get(known.card)
    ours = next((painter(choice) for choice in card.choices if choice.id == known.choice), "") if card and not known.base else ""
    return _plain(known.base or ours), frozenset(filter(None, (_plain(str(style.get("name", ""))) for style in known.styles)))


def _plain(name: str) -> str:
    return re.split(r"[\\/]", name)[-1].casefold()


def _named(call: Call, kind: Any, names: Iterable[str]) -> list[dict[str, Any]]:
    things, _ = library(call).look(call, kind)
    titles = {_plain(thing.file.name): thing.title for thing in things}
    return [{"id": name, "name": titles.get(name) or kind == "style" and own.called(call, name) or name.rsplit(".", 1)[0].replace("_", " "), "count": count} for name, count in Counter(names).most_common()]

