from __future__ import annotations

import json
import threading
from dataclasses import replace
from typing import Any

from . import events, texts
from .call import Call
from .places import read as opened
from .places import write

_lock = threading.Lock()


def read(call: Call) -> dict[str, Any]:
    """What the person chose for the desk itself, such as language, depth and skin. Each part keeps its choices under its own name."""
    try:
        return opened(call.places.data / "settings.json")
    except (OSError, ValueError):
        return {}


def change(call: Call, part: str, **chosen: Any) -> dict[str, Any]:
    with _lock:
        known = read(call)
        known[part] = {**known.get(part, {}), **chosen}
        write(call.places.data / "settings.json", json.dumps(known, ensure_ascii=False, indent=1))
    events.tell("settings", settings=known)
    return known


def language(call: Call) -> str:
    """The language the person chose on the desk, or the one their computer speaks."""
    return texts.nearest(read(call).get("desk", {}).get("language") or texts.computers())


def to_person(call: Call) -> Call:
    """The same call for what the person reads, whichever language the asking AI speaks."""
    return call if call.door == "page" else replace(call, language=language(call))
