"""What the person calls a LoRA or a base model, and how strong they usually wear it. It goes before what the file says of itself."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from ..hub import Answer, Call, Trouble, operation, places
from .files import same

if TYPE_CHECKING:
    from .library import Thing

LONGEST, STRONGEST = 80, 2.0


@operation(doors=("page",))
def name_thing(
    call: Call,
    id: Annotated[str, "Which LoRA or base model."],
    name: Annotated[str, "What the person calls it. Empty: its own name again."] = "",
    strength: Annotated[float, "How strong this LoRA is usually worn. Negative: as its maker says."] = -1.0,
) -> Answer:
    """Keep the person's name and usual strength for a LoRA or a base model. The file stays as it is."""
    from .library import library

    lib = library(call)
    thing = lib.find(call, "style", id) or lib.find(call, "base", id)
    if thing is None or thing.words_for:
        raise Trouble("unknown_thing", given=id)
    said = {**({"name": plain} if (plain := " ".join(name.split())[:LONGEST]) else {}), **({"strength": min(strength, STRONGEST)} if strength >= 0 else {})}
    all_ = {**kept(call), same(thing.file.name): said}
    places.write(_file(call), json.dumps({file: its for file, its in all_.items() if its}, indent=1, ensure_ascii=False))
    return Answer({"id": thing.file.id, **said})


def kept(call: Call) -> dict[str, dict[str, Any]]:
    if not _file(call).is_file():
        return {}
    try:
        told = places.read(_file(call))
    except (OSError, ValueError):
        return {}
    return {file: known for file, its in told.items() if isinstance(its, dict) and (known := _read(its))} if isinstance(told, dict) else {}


def _read(its: dict[str, Any]) -> dict[str, Any]:
    name, strength = its.get("name"), its.get("strength")
    return {**({"name": name} if isinstance(name, str) and name else {}), **({"strength": float(strength)} if isinstance(strength, (int, float)) and 0 <= strength <= STRONGEST else {})}


def worn_by(thing: Thing, said: dict[str, Any]) -> Thing:
    from .library import dressed

    facts = replace(thing.facts, strength=said["strength"]) if "strength" in said else thing.facts
    return dressed(replace(thing, facts=facts, called=said.get("name", "")))


def _file(call: Call) -> Path:
    return call.places.data / "own_names.json"
