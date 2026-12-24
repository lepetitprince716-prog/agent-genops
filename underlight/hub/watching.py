"""What the person has before their eyes: the sheet that lies open on their page, and what the page says went wrong. Some of that never reaches a sheet."""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Annotated, Any

from . import operations, sheets
from .call import Answer, Call, Next
from .operations import operation
from .troubles import Trouble


@dataclass(frozen=True)
class Page:
    sheet: str
    says: str
    buttons: tuple[dict[str, Any], ...]
    """What can be pressed under it: the operation, what it takes, and what stands on the button."""
    at: float


_pages: dict[str, Page] = {}


@operation(doors=("page",))
def page_shows(
    call: Call,
    page: Annotated[str, "The name ComfyUI gave its connection."],
    sheet: Annotated[str, "The sheet that lies open. Empty: none."] = "",
    says: Annotated[str, "What went wrong, as it stands there."] = "",
    buttons: Annotated[list[dict], "What can be pressed under it."] = [],
) -> Answer:
    """What a page shows now, told by the page itself. An AI hears it as what the person sees, so only a page at the computer counts."""
    if not call.far:
        _pages[page] = Page(sheet, says, tuple(one for one in buttons if isinstance(one.get("do"), str) and isinstance(one.get("with"), dict)), time.monotonic())
    return Answer({})


@operation(doors=("page",))
def page_in_front(call: Call) -> Answer:
    """Whether a page of the desk is open, and which sheet lies on it, for the program that would open another."""
    page = None if call.far else in_front()
    return Answer({"open": page is not None, "sheet": page.sheet if page else ""})


def in_front() -> Page | None:
    """The open page that was touched last."""
    connected = getattr(getattr(getattr(sys.modules.get("server"), "PromptServer", None), "instance", None), "sockets", {})
    for gone in [page for page in _pages if page not in connected]:
        _pages.pop(gone, None)
    return max(_pages.values(), key=lambda page: page.at, default=None)


def seen(call: Call) -> tuple[dict[str, str], Next | None]:
    """For an AI that names no sheet: what the person sees, and the first button as a call."""
    page = in_front() if call.door != "page" else None
    if page is None:
        return {}, None
    try:
        title = sheets.read(call, page.sheet).title if page.sheet else ""
    except Trouble:
        title = ""
    buttons = [one for one in page.buttons if operations.here(one["do"], one["with"])]
    said = [title and call.say("hub.page.sheet", sheet=title), page.says and call.say("hub.page.says", says=page.says), buttons and call.say("hub.page.buttons", buttons=" / ".join(f"“{one.get('say', '')}”" for one in buttons))]
    following = Next(buttons[0]["do"], buttons[0]["with"], call.say("hub.next.button", button=buttons[0].get("say", ""))) if buttons else None
    return {"the_person_sees": " ".join(filter(None, said)) or call.say("hub.page.empty")}, following


def address(call: Call) -> dict[str, str]:
    """Where the person finds the pictures, while no page is open."""
    return {"for_the_person": call.say("hub.page.closed", address=f"{call.comfy.url}/underlight/")} if call.door == "chat" and call.comfy and in_front() is None else {}
