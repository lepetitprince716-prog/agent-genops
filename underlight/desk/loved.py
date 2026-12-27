"""Which base models and LoRAs the person gave a heart. They lie on top in the menus of the slip."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal

from ..hub import Answer, Call, operation, places

KINDS = ("base", "style")
Kind = Literal["base", "style"]


@operation(doors=("page",))
def list_loved(call: Call) -> Answer:
    """The base models and LoRAs with a heart, by name, the first one first."""
    return Answer(_loved(call))


@operation(doors=("page",))
def love(
    call: Call,
    kind: Annotated[Kind, "A base model or a LoRA."],
    name: Annotated[str, "The id of a model of the desk, or the name of a file."],
    on: Annotated[bool, "False takes the heart away again."] = True,
) -> Answer:
    """Give a base model or a LoRA a heart, or take it back."""
    now = _loved(call)
    now[kind] = [one for one in now[kind] if one != name] + ([name] if on and name else [])
    places.write(_file(call), json.dumps(now, indent=1, ensure_ascii=False))
    return Answer(now)


def _loved(call: Call) -> dict[str, list[str]]:
    try:
        told = places.read(_file(call))
    except (OSError, ValueError):
        told = {}
    return {kind: [name for name in told.get(kind, []) if isinstance(name, str)] if isinstance(told, dict) and isinstance(told.get(kind, []), list) else [] for kind in KINDS}


def _file(call: Call) -> Path:
    return call.places.data / "loved.json"
