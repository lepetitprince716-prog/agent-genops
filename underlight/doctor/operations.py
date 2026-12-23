from __future__ import annotations

import time
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation, settings, spelled, texts
from . import aside, report as reports
from .around import Around
from .checks import Looked, Wrong, look_over
from .mending import mend_for

_STATES = {"": "repaired", "start": "changed, the next start will show", "restart": "repaired after a restart", "unseen": "changed, but the computer was too busy to look whether it holds", "drawing": "drawing again", "downloading": "repaired once the download is over"}


@operation(offline=True)
def check_computer(call: Call, report: Annotated[bool, "Also write a short report without names or folders, to paste into a forum or give to another AI."] = False) -> Answer:
    """Look at the computer, ComfyUI, its node packs, the model files and the last picture, and say what is wrong, worst first. Call it when something fails or looks wrong, also while ComfyUI is closed."""
    began = time.monotonic()
    around = Around(call)
    looked = look_over(call, around)
    told = {
        "computer": reports.computer(around),
        "wrong": [_for_page(call, one) if call.door == "page" else _in_words(call, one) for one in looked.wrong],
        "fine": _fine(call, looked),
        "seconds": round(time.monotonic() - began, 1),
    }
    if report:
        told["report"] = reports.write(call, around, looked)
    return Answer(told, _first_repair(call, looked.wrong))


def _question(call: Call, id: str, undo: bool = False) -> dict[str, Any] | None:
    if undo:
        return None
    wrong = _find(Around(call), id)
    mend = wrong and mend_for(wrong.trouble.code)
    if mend is None or not mend.asks:
        return None
    if not call.comfy:
        raise Trouble("ask_on_the_desk", Repair("open_desk"), what=wrong.trouble.told(call.language)["say"])
    return {"question": texts.say(settings.language(call), f"doctor.ask.{wrong.trouble.code}", **wrong.trouble.facts)}


@operation(writes=True, offline=True, asks=_question)
def repair(
    call: Call,
    id: Annotated[str, "What to repair: an id from check_computer."],
    undo: Annotated[bool, "Take this repair back and put everything where it was."] = False,
) -> Answer:
    """Repair one thing that check_computer found, then look again. It says repaired only when the trouble is gone."""
    if undo:
        return Answer({"id": id, "state": "undone", "back": aside.put_back(call, id)}, Next("check_computer", {}, call.say("doctor.next.look_again")))
    around = Around(call)
    looked = look_over(call, around)
    wrong = _among(looked, id)
    if wrong is None:
        if going := _among(looked, "start_goes_on"):
            raise going.trouble
        if looked.unknown:
            raise Trouble("not_looked_at", Repair("repair", {"id": id}), checks=_named(call, looked.unknown))
        return Answer({"id": id, "state": "fine", "did": call.say("doctor.did.nothing")}, Next("check_computer", {}, call.say("doctor.next.look_again")))
    mend = mend_for(wrong.trouble.code)
    if mend is None:
        raise wrong.trouble
    done = mend.work(around, wrong)
    later = done.later
    if not later:
        after = look_over(call, around.again())
        if _among(after, id):
            raise Trouble("repair_did_not_hold", Repair("repair", {"id": id, "undo": True}), what=wrong.trouble.told(call.language)["say"])
        if looked.by[id] in after.unknown:
            later = "unseen"
    told = {"id": id, "state": _STATES[later], "did": call.say(f"doctor.did.{done.did}", **done.facts), **done.result}
    restart = Next("restart_comfyui", {}, call.say("doctor.next.restart")) if done.later == "restart" else None
    return Answer(told, done.next or restart or Next("check_computer", {}, call.say("doctor.next.look_again")))


def _find(around: Around, id: str) -> Wrong | None:
    return _among(look_over(around.call, around), id)


def _among(looked: Looked, id: str) -> Wrong | None:
    return next((one for one in looked.wrong if one.id == id), None)


def _for_page(call: Call, one: Wrong) -> dict[str, Any]:
    return {"id": one.id, "weight": one.weight, **one.trouble.told(call.language)}


def _in_words(call: Call, one: Wrong) -> str:
    """The same for an AI: the sentence, then what to call."""
    told = one.trouble.told(call.language)
    ways = [f"{spelled(call.door, way['do'], way['with']) or 'for the person, on the desk'}: {way['say']}" for way in told["repairs"]]
    return " | ".join([told["say"], *filter(None, [told.get("details")]), *ways])


def _fine(call: Call, looked: Looked) -> str:
    said = [call.say("doctor.fine", checks=_named(call, looked.fine))] if looked.fine else []
    if looked.unknown:
        said.append(call.say("doctor.unknown", checks=_named(call, looked.unknown)))
    return " ".join(said)


def _named(call: Call, checks: tuple[str, ...]) -> str:
    return call.say("doctor.and").join(call.say(f"doctor.check.{id}") for id in checks)


def _first_repair(call: Call, wrong: tuple[Wrong, ...]) -> Next | None:
    for one in wrong:
        for way in one.trouble.told(call.language)["repairs"]:
            return Next(way["do"], way["with"], way["say"])
    return None
