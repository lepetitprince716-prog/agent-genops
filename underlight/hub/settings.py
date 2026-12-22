from __future__ import annotations

import json
import threading
from typing import Any

from . import events
from .call import Call
from .places import write

_lock = threading.Lock()


def read(call: Call) -> dict[str, Any]:
    """What the person chose for the desk itself, such as language, depth and skin. Each part keeps its choices under its own name."""
    try:
        return json.loads((call.places.data / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def change(call: Call, part: str, **chosen: Any) -> dict[str, Any]:
    with _lock:
        known = read(call)
        known[part] = {**known.get(part, {}), **chosen}
        write(call.places.data / "settings.json", json.dumps(known, ensure_ascii=False, indent=1))
    events.tell("settings", settings=known)
    return known
