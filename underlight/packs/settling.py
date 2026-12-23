"""After the start: the set that answered is the one in use from now on. What went wrong before is asked about on the desk."""
from __future__ import annotations

import logging
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..hub import Call, events, places, requests, settings
from ..hub.comfy import Comfy
from . import at_start, sets, standing
from .offers import offers

log = logging.getLogger("underlight")


def on_trial() -> bool:
    return bool(os.environ.get(at_start.TRY))


def watch_start(server: Any) -> None:
    server.loop.create_task(_settle_when_open(server))


async def _settle_when_open(server: Any) -> None:
    import asyncio

    while not hasattr(server, "port"):
        await asyncio.sleep(0.2)
    here = places.inside()
    call = Call("en", "page", here, Comfy(f"http://127.0.0.1:{server.port}"))
    while not await asyncio.to_thread(call.running().answers):
        await asyncio.sleep(0.5)
    try:
        await asyncio.to_thread(settle, replace(call, language=settings.language(call)))
    except Exception:
        log.exception("the packs of this start were not settled")


def settle(call: Call) -> None:
    home = sets.home(call)
    if not (home / "sets.json").exists():
        return
    state = at_start.read(home)
    if state["starting"] and at_start_loaded():
        number = state["starting"]["set"]
        lost = _not_loaded(state["sets"][number])
        state = sets.change(call, lambda known: _refuse(known, number, lost) if lost else _keep(known, number))
        log.info("Underlight: set %s %s", number, f"was taken back, {', '.join(lost)} did not load" if lost else "is in use")
    for one in state["news"]:
        if one["code"] in ("came_back", "not_loaded", "changed"):
            _ask_again(call, state, one)
    events.tell("packs")
    if packs := sets.in_use(state)["packs"]:
        standing.refresh(home, lambda: _warn(call, packs))
        _warn(call, packs)


def at_start_loaded() -> bool:
    """Whether this process is the one whose start is being watched, and not a second ComfyUI with the same folders."""
    return bool(getattr(sys.modules.get("underlight_packs_at_start"), "_held", None))


def _not_loaded(chosen: dict[str, Any]) -> list[str]:
    import nodes

    return [pack["name"] for pack in chosen["packs"] if Path(pack["path"]).name not in nodes.LOADED_MODULE_DIRS]


def _keep(state: dict[str, Any], number: str) -> None:
    state.update(now=number, starting=None, proven=sorted({*state["proven"], number}, key=int), news=[one for one in state["news"] if one["code"] != "arrived"])


def _refuse(state: dict[str, Any], number: str, lost: list[str]) -> None:
    back = at_start.proven_before(state, number)
    state.update(now=back, next=back, starting=None)
    at_start.tell(state, "not_loaded", set=number, to=back, packs=lost)


def _ask_again(call: Call, state: dict[str, Any], news: dict[str, Any]) -> None:
    """The desk shows open questions by itself, so the person reads this without looking for it."""
    kept = {(pack["id"], pack["version"]) for pack in state["sets"].get(state["next"], sets.NONE)["packs"]}
    tried = state["sets"].get(news["set"], sets.NONE)["packs"]
    gone = [pack for pack in tried if (pack["id"], pack["version"]) not in kept and pack["id"] in offers()] or [pack for pack in tried if pack["id"] in news.get("packs", ())]
    if gone and not any(request.do == "try_pack_again" for request in requests.waiting()):
        requests.file(call, "try_pack_again", {"pack": gone[0]["id"]}, {"pack": gone[0]["name"]})


def _warn(call: Call, packs: list[dict[str, Any]]) -> None:
    """A version in use that the registry withdrew. The person decides, because their graphs may need it."""
    for pack in packs:
        said = standing.known(sets.home(call)).get(pack["id"], {})
        if said.get("version") == pack["version"] and said["state"] not in standing.GOOD and not any(request.do == "take_back_pack" and request.given == {"pack": pack["id"]} for request in requests.waiting()):
            requests.file(call, "take_back_pack", {"pack": pack["id"]}, {"pack": pack["name"], "why": call.say("packs.withdrawn_since", pack=pack["name"])})
