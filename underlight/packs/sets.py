"""Sets of packs. A set is every pack in its exact version with the Python packages they add. Changing anything makes a new set; taking back points at an older one."""
from __future__ import annotations

import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..hub import Call, Trouble
from . import at_start, packages
from .offers import Offer, offers

NONE = {"packs": [], "python": [], "before": ""}
_changing = threading.RLock()


def home(call: Call) -> Path:
    return at_start.home(call.places.user)


def wanted(state: dict[str, Any]) -> dict[str, Any]:
    """The set that the next start uses."""
    return state["sets"].get(state["next"], NONE)


def in_use(state: dict[str, Any]) -> dict[str, Any]:
    return state["sets"].get(state["now"], NONE)


def with_pack(call: Call, chosen: dict[str, Any], offer: Offer, instead_of: Iterable[str]) -> dict[str, Any]:
    others = [pack for pack in chosen["packs"] if pack["id"] != offer.id]
    python = packages.needed(home(call), offer, [folder for pack in others for folder in pack["python"]])
    return _built([*others, {"id": offer.id, "name": offer.name, "version": offer.version, "path": offer.path, "python": python, "instead_of": sorted(instead_of)}])


def without_pack(call: Call, state: dict[str, Any], id: str) -> dict[str, Any]:
    """The pack as it was before: the version before this one, or gone."""
    chosen = wanted(state)
    now = next((pack for pack in chosen["packs"] if pack["id"] == id), None)
    if now is None:
        raise Trouble("pack_not_here", pack=offers()[id].name if id in offers() else id)
    earlier, number = now, state["next"]
    while earlier == now and (number := state["sets"][number]["before"]):
        earlier = next((pack for pack in state["sets"][number]["packs"] if pack["id"] == id), None)
    others = [pack for pack in chosen["packs"] if pack["id"] != id]
    before = state["sets"].get(chosen["before"], NONE)
    kept = [*others, *([earlier] if earlier and earlier != now else [])]
    if _same(before["packs"], kept):
        return before
    return _built(kept)


def begin_next(call: Call, chosen: dict[str, Any]) -> str:
    """Write the set down for the next start and return its number."""
    with _changing:
        state = at_start.read(home(call))
        number = next((n for n, known in state["sets"].items() if _same(known["packs"], chosen["packs"]) and n == wanted(state)["before"]), "")
        if not chosen["packs"]:
            number = ""
        elif not number:
            number = str(max(map(int, state["sets"]), default=0) + 1)
            state["sets"][number] = {**chosen, "before": state["next"], "made_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        state.update(next=number, news=[])
        at_start.write(home(call), state)
        return number


def change(call: Call, act: Any) -> dict[str, Any]:
    with _changing:
        state = at_start.read(home(call))
        act(state)
        at_start.write(home(call), state)
        return state


def _built(packs: list[dict[str, Any]]) -> dict[str, Any]:
    packs = sorted(packs, key=lambda pack: pack["id"] in offers() and offers()[pack["id"]].loads_last)
    return {"packs": packs, "python": sorted({folder for pack in packs for folder in pack["python"]}), "before": ""}


def _same(one: list[dict[str, Any]], other: list[dict[str, Any]]) -> bool:
    def key(packs: list[dict[str, Any]]) -> list[tuple[str, str]]:
        return sorted((pack["id"], pack["version"]) for pack in packs)

    return key(one) == key(other)
