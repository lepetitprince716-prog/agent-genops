from __future__ import annotations

import time
from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation, settings, spelled, texts, watching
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
    if not around.running and call.door != "page" and not any(one.weight == "shut" or one.id == "start_goes_on" for one in looked.wrong):
        # Nothing keeps it from starting. That it is closed is still why nothing moves.
        looked = replace(looked, wrong=(Wrong(Trouble("comfy_not_running", Repair("open_desk")), "shut"), *looked.wrong), fine=tuple(id for id in looked.fine if id != "start"))
    sees, press = watching.seen(call)
    if call.door != "page":  # somebody asks because of a picture, not because of a driver
        looked = replace(looked, wrong=tuple(sorted(looked.wrong, key=lambda one: one.weight != "shut" and looked.by.get(one.id) != "last_picture")))
    told = {
        **sees,
        "computer": reports.computer(around, call.language),
        "wrong": [_for_page(call, one) if call.door == "page" else _in_words(call, one) for one in looked.wrong],
        "fine": _fine(call, looked),
        "seconds": round(time.monotonic() - began, 1),
    }
    if call.door != "page" and not looked.wrong and press is None:
        told["so"] = call.say("doctor.nothing_wrong")
    if report:
        told["report"] = reports.write(call, around, looked)
    return Answer(told, press or _first_repair(call, looked.wrong))


def _question(call: Call, id: str, undo: bool = False) -> dict[str, Any] | None:
    if undo:
        return None
    wrong = _found(call, look_over(call), id)
    mend = wrong and mend_for(wrong.trouble.code)
    if mend is None or not mend.asks:
        return None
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
    wrong = _found(call, looked, id)
    if wrong is None and not texts.has(f"trouble.{id.partition(':')[0]}"):
        raise Trouble("finds_nothing_called_so", Repair("check_computer"), given=id)
    if wrong is None:
        return Answer({"id": id, "state": "fine", "did": call.say("doctor.did.nothing")}, Next("check_computer", {}, call.say("doctor.next.look_again")))
    mend = mend_for(wrong.trouble.code)
    if mend is None and call.door == "page":
        raise wrong.trouble
    if mend is None:
        way = _first_repair(call, (wrong,))
        return Answer({"id": id, "state": "not repaired", "why": call.say("doctor.not_by_repair" if way else "doctor.by_the_person")}, way)
    if mend.asks and call.door != "page" and not call.agreed:
        raise _not_looked_at(call, id, (looked.by[id],))
    done = mend.work(around, wrong)
    later = done.later
    if not later:
        after = look_over(call, around.again())
        if _among(after, id):
            still = _among(after, id).trouble.told(call.language)
            back = [Repair("repair", {"id": id, "undo": True})] if aside.can_go_back(call, id) else []
            raise Trouble("repair_did_not_hold", *back, what=" ".join(filter(None, [still["say"], still.get("details")])))
        if looked.by[id] in after.unknown:
            later = "unseen"
    told = {"id": id, "state": _STATES[later], "did": call.say(f"doctor.did.{done.did}", **done.facts), **done.result}
    restart = Next("restart_comfyui", {}, call.say("doctor.next.restart")) if done.later == "restart" else None
    return Answer(told, done.next or restart or Next("check_computer", {}, call.say("doctor.next.look_again")))


def _found(call: Call, looked: Looked, id: str) -> Wrong | None:
    """None only when everything was looked at: what was not seen in time can be what the person has to allow."""
    if wrong := _among(looked, id):
        return wrong
    if going := _among(looked, "start_goes_on"):
        raise going.trouble
    if looked.unknown:
        raise _not_looked_at(call, id, looked.unknown)
    return None


def _not_looked_at(call: Call, id: str, checks: tuple[str, ...]) -> Trouble:
    return Trouble("not_looked_at", Repair("repair", {"id": id}), checks=_named(call, checks))


def _among(looked: Looked, id: str) -> Wrong | None:
    return next((one for one in looked.wrong if one.id == id), None)


def _for_page(call: Call, one: Wrong) -> dict[str, Any]:
    return {"id": one.id, "weight": one.weight, **one.trouble.told(call.language)}


def _in_words(call: Call, one: Wrong) -> str:
    """The same for an AI: the sentence, then what to call or that only the person can do it, and the name of the finding."""
    told = one.trouble.told(call.language)
    ways = [f"{spelled(call.door, way['do'], way['with']) or 'for the person, on the page'}: {way['say']}" for way in told["repairs"]]
    return " | ".join([told["say"], *filter(None, [told.get("details")]), *(ways or [call.say("doctor.by_the_person")])]) + f" [{one.id}]"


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
