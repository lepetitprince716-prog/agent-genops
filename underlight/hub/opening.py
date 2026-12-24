from __future__ import annotations

import time
import webbrowser
from typing import Annotated

from . import sheets
from .call import Answer, Call, Next
from .client import starting
from .comfy import Comfy, Refused
from .operations import operation
from .troubles import Repair, Trouble

_PATIENCE = 40


@operation(writes=True, offline=True)
def open_desk(
    call: Call,
    sheet: Annotated[str, 'Empty: your last one. "k7dq/v3" lays an older version on top.'] = "",
    beside: Annotated[bool, "True when you can open the address you get in a pane beside this chat. Else their browser opens."] = False,
) -> Answer:
    """Show the person a sheet. Starts ComfyUI first if it is closed."""
    comfy = call.comfy or _start(call)
    if comfy is None:
        given = {**({"sheet": sheet} if sheet else {}), **({"beside": True} if beside else {})}
        return Answer({"starting": True}, Next("open_desk", given, call.say("hub.next.still_starting")))
    sheet, _, version = sheet.partition("/")
    if version and not sheet:
        sheet = sheets.read(call).id
    if version:
        # ComfyUI keeps the sheets while it runs, and an open page hears of it there.
        laid = comfy.post("/underlight/do/put_on_top", {"sheet": sheet, "version": version}, headers={"X-Underlight-Door": "page"})
        if not laid["ok"]:
            raise Trouble.again(laid["trouble"])
    address = f"{comfy.url}/underlight/" + (f"#{sheet}" if sheet else "")
    came = {} if beside else {"page": call.say("hub.page.lies_open" if _lies_open(comfy, sheet) else "hub.opened" if webbrowser.open(address) else "hub.not_opened")}
    last = sheet or next((paper.id for paper in sheets.recent(call, 1)), "")
    nodes = _has_nodes(call, last)
    told = {"open_in_your_pane" if beside else "address": address, **came, "comfyui": call.say("hub.was_closed" if call.comfy is None else "hub.ran_already"), **({"on_top": version} if version else {}), **({"as_a_workflow": f"{comfy.url}/" + (f"?underlight={last}" if last else "")} if nodes else {})}
    if not nodes:
        return Answer(told, Next("list_cards", {}, call.say("hub.next.only_brought")))
    return Answer(told, None if sheet else Next("list_cards", {}, call.say("hub.next.cards")))


def _lies_open(comfy: Comfy, sheet: str) -> bool:
    """A page that shows this sheet already is enough. It follows by itself what is drawn there."""
    try:
        page = comfy.post("/underlight/do/page_in_front", {}, timeout=5, headers={"X-Underlight-Door": "page"})
        return bool(page["ok"] and page["result"]["open"] and sheet in ("", page["result"]["sheet"]))
    except (OSError, ValueError, KeyError, TypeError, Refused):
        return False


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
