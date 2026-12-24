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
        paper = sheets.read(call, sheet.partition("/")[0])
    except Trouble:
        return "", ""
    return paper.id, paper.now


def surely_meant(call: Call, sheet: str, anew: bool) -> None:
    """An order without a sheet goes on with the last one. After a refused order for something new nobody can tell whether that is meant."""
    last = _last.get(call.who)
    if call.door == "chat" and last and last.nameless and not sheet and not anew:
        raise Trouble("which_sheet")


def refused(call: Call, operation: str, sheet: str, anew: bool, why: dict[str, Any] | None) -> None:
    """`anew`: it would have begun a sheet of its own."""
    if call.door != "chat":
        return
    last = _last.get(call.who, Order())
    nameless = last.nameless if why and why["code"] == "which_sheet" else not sheet and anew and why is not None
    _note(call, Order(last.begun, operation, why, _top(call, sheet), nameless))


def went(call: Call, answer: Answer) -> None:
    if call.door == "chat" and isinstance(answer.result, dict) and answer.result.get("version"):
        begun = answer.next is not None and answer.next.do == "wait"
        _note(call, Order((answer.result["sheet"], answer.result["version"]) if begun else None))


def unfinished(call: Call, id: str, paper: sheets.Sheet | None) -> Answer | None:
    """The answer to somebody who waits although nothing was begun. None: there is something to tell."""
    last = _last.get(call.who)
    if call.door != "chat":
        return None
    if not last and not id and not call.talk.sheet and not (paper and (paper.now and paper.version().state == "yours" or sheets.turned_on(paper))):
        return Answer({"begun": False, "say": call.say("hub.nothing_ordered"), **_last_picture(call, paper)})
    if not last or not last.refused:
        return None
    if paper and last.begun == (paper.id, paper.now):
        return None
    if id and last.nameless or paper and paper.id == last.on[0] and paper.now != last.on[1] or id and paper and paper.id != last.on[0]:
        return None
    return Answer({"begun": False, "say": _said(call, last), **(_lies(call, paper) if id or call.talk.sheet else {})})


def _lies(call: Call, paper: sheets.Sheet | None) -> dict[str, str]:
    """What can be seen on the sheet. A version that failed shows nothing, so the last picture under it is named."""
    if not paper or not paper.now:
        return {}
    top = paper.version()
    if top.picture:
        return {"lies_on_top": call.say("hub.lies_on_top", sheet=paper.title, version=top.id)}
    return {**({"failed_before": sheets.undrawn(call, paper, top).told(call.language)["say"]} if top.trouble else {}), **_last_picture(call, paper)}


def _last_picture(call: Call, paper: sheets.Sheet | None) -> dict[str, str]:
    drawn = [version for version in paper.versions if version.picture] if paper else []
    seen = next((version for version in drawn if version.id == paper.now), drawn[-1]) if drawn else None
    return {"last_picture": call.say("hub.last_picture", sheet=paper.title, version=seen.id)} if seen else {}


def still_refused(call: Call, paper: sheets.Sheet) -> dict[str, str]:
    """Said with a sheet that somebody looks at instead of waiting, until something else is ordered."""
    last = _last.get(call.who)
    if call.door == "chat" and last and last.refused and (last.nameless or (paper.id, paper.now) in (last.on, last.begun)):
        return {"last_order": _said(call, last)}
    return {}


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
