from __future__ import annotations

import time
import webbrowser
from typing import Annotated

from .call import Answer, Call, Next
from .comfy import Comfy
from .operations import operation
from .troubles import Repair, Trouble

_PATIENCE = 40


@operation(offline=True)
def open_desk(call: Call, sheet: Annotated[str, "Open this sheet. Leave empty for the one last worked on."] = "") -> Answer:
    """Show the person a picture or a sheet: opens the desk in their browser. Starts ComfyUI first if it is closed."""
    comfy = call.comfy or _start(call)
    if comfy is None:
        return Answer({"starting": True}, Next("open_desk", {"sheet": sheet} if sheet else {}, call.say("hub.next.still_starting")))
    address = f"{comfy.url}/underlight/" + (f"#{sheet}" if sheet else "")
    webbrowser.open(address)
    return Answer({"address": address}, None if sheet else Next("list_cards", {}, call.say("hub.next.cards")))


def _start(call: Call) -> Comfy | None:
    """Starts ComfyUI, or goes on waiting for the one that is starting. None when it needs longer than one call may last."""
    from ..setup import starting

    started = starting.begin(call)
    comfy, until = Comfy(started.url), time.monotonic() + _PATIENCE
    while time.monotonic() < until:
        if comfy.has_underlight():
            return comfy
        if not starting.alive(started):
            raise Trouble("comfy_did_not_start", Repair("check_computer"), Repair("open_desk"), folder=str(call.places.comfy))
        time.sleep(0.5)
    return None
