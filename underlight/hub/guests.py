"""Which AI is at the table, what it is doing now, and whether one listens for the person. The page shows it; after a minute without a call the AI has put its pen down."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

from . import events, jobs, settings, sheets, texts
from .call import Call

QUIET, LONGEST = 60, 3600
BREATH = 1
"""Seconds in which a chat that listened may listen again before anybody hears that it is gone."""
log = logging.getLogger("underlight")
_changed = threading.Condition()


@dataclass
class Guest:
    who: str
    doing: str
    """The key of a text, such as `hub.doing.make`."""
    heard: float
    at: str = ""
    """The operation whose word this is."""


@dataclass(frozen=True, eq=False)
class Listener:
    """A chat that holds a connection to the desk and waits for what the person asks. `since` goes on through a restart of ComfyUI."""

    who: str
    chat: str
    since: float


_now: Guest | None = None
_ears: list[Listener] = []
_said_listens = ""
_working: dict[str, str] = {}
"""The chat that worked on a sheet last."""


def listens() -> str:
    """The name of the AI that hears a press on the page now."""
    newest = max(_ears, key=lambda ear: ear.since, default=None)
    return newest.who if newest else ""


def sits_down(who: str, chat: str, ago: float = 0) -> Listener:
    ear = Listener(who, chat, time.monotonic() - ago)
    with _changed:
        _ears.append(ear)
    _tell_ears()
    return ear


def gets_up(ear: Listener) -> None:
    with _changed:
        _ears.remove(ear)
    timer = threading.Timer(BREATH, _tell_ears)
    timer.daemon = True
    timer.start()


def works_on(chat: str, sheet: str) -> None:
    if chat and sheet:
        _working[sheet] = chat


def who_hears(sheet: str, beside: str = "") -> Listener | None:
    """The one that gets what is asked on this sheet: in the program whose window shows the page, the chat that worked on the sheet last, else the newest."""
    with _changed:
        return max(_ears, key=lambda ear: (bool(beside) and ear.who.lower() == beside.lower(), ear.chat == _working.get(sheet), ear.since), default=None)


def _tell_ears() -> None:
    global _said_listens
    with _changed:
        if listens() == _said_listens:
            return
        _said_listens = listens()
    _tell(_now)


def comes(call: Call, operation: str, given: dict[str, Any]) -> None:
    """An AI calls. What it is doing changes with the calls that have a word for it; every other one only shows that it is still there."""
    global _now
    try:
        doing = _doing(call, operation, given)
        with _changed:
            before = _now
            if not doing and before is None:
                return
            _now = Guest(call.ai or (before.who if before else ""), doing or before.doing, time.monotonic(), operation if doing else before.at)
            if before is None:
                threading.Thread(target=_watch, name="underlight guest", daemon=True).start()
        if before is None or (before.who, before.doing) != (_now.who, _now.doing):
            _tell(_now)
        if call.ai and last(call) != call.ai:
            settings.change(call, "guest", who=call.ai)
    except Exception:
        log.exception("could not tell who is at the table")


def made(operation: str, sheet: str) -> None:
    """The call is through. What it began on this sheet goes on, and the AI is at it until that is over."""
    here = _now
    if here and here.at == operation:
        threading.Thread(target=lambda: (jobs.wait(sheet, LONGEST), stops(operation, here.doing)), name="underlight guest draws", daemon=True).start()


def stops(operation: str, doing: str = "") -> None:
    """Nothing comes of this call, or it is over: the AI puts its pen down at once."""
    global _now
    with _changed:
        gone = _now
        if gone is None or gone.at != operation or doing and gone.doing != doing:
            return
        _now = None
        _changed.notify_all()
    _tell(gone, over=True)


def told(call: Call) -> dict[str, Any]:
    """For a page that opens: the AI that called last, and what it is doing if it still is."""
    here = _now
    return {"who": here.who if here else last(call), "doing": {"text": here.doing} if here and texts.has(here.doing) else None, "listens": "" if call.far else listens()}


def last(call: Call) -> str:
    return settings.read(call).get("guest", {}).get("who", "")


def _doing(call: Call, operation: str, given: dict[str, Any]) -> str:
    known = texts.everything("en")
    if operation == "make":
        card = given.get("card") or (_card_of(sheets.read(call, given["sheet"])) if given.get("sheet") else "")
        if (key := f"card.{card}.doing") in known:
            return key
    return key if (key := f"hub.doing.{operation}") in known else ""


def _card_of(paper: sheets.Sheet) -> str:
    return paper.version().card if paper.now else ""


def _watch() -> None:
    global _now
    with _changed:
        while _now and (left := _now.heard + QUIET - time.monotonic()) > 0:
            _changed.wait(left)
        gone, _now = _now, None
    if gone:
        _tell(gone, over=True)


def _tell(guest: Guest | None, over: bool = False) -> None:
    events.tell("at_work", who=guest.who if guest else "", doing={"text": guest.doing} if guest and not over else None, listens=listens())
