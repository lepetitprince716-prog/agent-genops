"""What came of the last order of each conversation, so that `wait` never shows an older picture as its answer."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from . import sheets
from .call import Answer, Call
from .troubles import Trouble

_MOST = 200


@dataclass(frozen=True)
class Order:
    begun: tuple[str, str] | None = None
    """The sheet and the version that were begun and not told of yet."""
    refused: str = ""
    """The operation of which nothing came."""
    why: dict[str, Any] | None = None
    """Its trouble. None: it only brought back how to write for the model."""
    on: tuple[str, str] = ("", "")
    """The sheet it was meant for, and what lay on top of it then."""
    nameless: bool = False
    """It began with words and named no sheet, so the next one cannot go on with it."""


_last: dict[str, Order] = {}


def _note(call: Call, order: Order) -> None:
    _last.pop(call.who, None)
    _last[call.who] = order
    while len(_last) > _MOST:
        del _last[next(iter(_last))]


def _top(call: Call, sheet: str) -> tuple[str, str]:
    try:
        paper = sheets.read(call, sheet)
    except Trouble:
        return "", ""
    return paper.id, paper.now


def _words(given: dict[str, Any]) -> bool:
    return bool(given.get("idea") or given.get("prompt"))


def surely_meant(call: Call, given: dict[str, Any]) -> None:
    """An order without a sheet goes on with the last one. After a refused order for something new nobody can tell whether that is meant."""
    last = _last.get(call.who)
    if call.door == "chat" and last and last.nameless and not given.get("sheet") and not _words(given):
        raise Trouble("which_sheet")


def refused(call: Call, operation: str, given: dict[str, Any], why: dict[str, Any] | None) -> None:
    if call.door != "chat":
        return
    last = _last.get(call.who, Order())
    sheet = str(given.get("sheet") or "")
    nameless = last.nameless if why and why["code"] == "which_sheet" else not sheet and _words(given) and why is not None
    _note(call, Order(last.begun, operation, why, _top(call, sheet), nameless))


def went(call: Call, answer: Answer) -> None:
    if call.door == "chat" and isinstance(answer.result, dict) and answer.result.get("version"):
        begun = answer.next is not None and answer.next.do == "wait"
        _note(call, Order((answer.result["sheet"], answer.result["version"]) if begun else None))


def unfinished(call: Call, id: str, paper: sheets.Sheet | None) -> Answer | None:
    """The answer to somebody who waits although nothing was begun. None: there is something to tell."""
    last = _last.get(call.who)
    if call.door != "chat" or not last or not last.refused:
        return None
    if paper and last.begun == (paper.id, paper.now):
        return None
    if id and last.nameless or paper and paper.id == last.on[0] and paper.now != last.on[1] or id and paper and paper.id != last.on[0]:
        return None
    lies = {"lies_on_top": call.say("hub.lies_on_top", sheet=paper.title, version=paper.now)} if paper and paper.now else {}
    return Answer({"begun": False, "say": _said(call, last), **lies})


def told(call: Call, paper: sheets.Sheet) -> dict[str, str]:
    """Said with a picture that was begun before the refused order, once: whoever waits again waits for the refused one. Also with a sheet that is asked for by its name."""
    last = _last.get(call.who)
    if call.door != "chat" or not last or last.begun != (paper.id, paper.now) and not last.nameless:
        return {}
    _last[call.who] = replace(last, begun=None)
    return {"last_order": _said(call, last)} if last.refused else {}


def _said(call: Call, order: Order) -> str:
    if order.why is None:
        return call.say("hub.nothing_begun.words", order=order.refused)
    return call.say("hub.nothing_begun", order=order.refused, why=Trouble.again(order.why).told(call.language)["say"])
