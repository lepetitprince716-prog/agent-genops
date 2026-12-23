from __future__ import annotations

import time
import webbrowser
from typing import Annotated

from . import sheets
from .call import Answer, Call, Next
from .client import starting
from .comfy import Comfy
from .operations import operation
from .troubles import Repair, Trouble

_PATIENCE = 40


@operation(offline=True)
def open_desk(
    call: Call,
    sheet: Annotated[str, "Empty: your last one."] = "",
    beside: Annotated[bool, "True when you can open an address in a browser pane beside this chat: open the one you get. Else their browser opens."] = False,
) -> Answer:
    """Show the person a sheet, its picture and parameters. Starts ComfyUI first if it is closed."""
    comfy = call.comfy or _start(call)
    if comfy is None:
        given = {**({"sheet": sheet} if sheet else {}), **({"beside": True} if beside else {})}
        return Answer({"starting": True}, Next("open_desk", given, call.say("hub.next.still_starting")))
    address = f"{comfy.url}/underlight/" + (f"#{sheet}" if sheet else "")
    if not beside:
        webbrowser.open(address)
    last = sheet or next((paper.id for paper in sheets.recent(call, 1)), "")
    nodes = _has_nodes(call, last)
    told = {"open_in_your_pane" if beside else "address": address, **({"as_a_workflow": f"{comfy.url}/" + (f"?underlight={last}" if last else "")} if nodes else {})}
    if not nodes:
        return Answer(told, Next("list_cards", {}, call.say("hub.next.only_brought")))
    return Answer(told, None if sheet else Next("list_cards", {}, call.say("hub.next.cards")))


def _has_nodes(call: Call, sheet: str) -> bool:
    """A clip or a solid that was only brought in was made by no graph."""
    try:
        version = sheets.read(call, sheet).version() if sheet else None
    except Trouble:
        return True
    return version is None or bool(version.card) or version.is_still


def _start(call: Call) -> Comfy | None:
    """Starts ComfyUI, or goes on waiting for the one that is starting. None when it needs longer than one call may last."""
    started = starting.begin(call)
    comfy, until = Comfy(started.url), time.monotonic() + _PATIENCE
    while time.monotonic() < until:
        if comfy.has_underlight():
            return comfy
        if not starting.alive(started):
            raise Trouble("comfy_did_not_start", Repair("check_computer"), Repair("open_desk"), folder=str(call.places.comfy))
        time.sleep(0.5)
    return None
