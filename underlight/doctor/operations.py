from __future__ import annotations

import json
import time
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation, settings, texts
from . import aside, report as reports
from .around import Around
from .checks import Looked, Wrong, look_over
from .mending import mend_for

_STATES = {"": "repaired", "start": "changed, the next start will show", "restart": "repaired after a restart", "drawing": "drawing again", "downloading": "repaired once the download is over"}


@operation(offline=True)
def check_computer(call: Call, report: Annotated[bool, "Also write a short report without names or folders, which the person can paste into a forum or give to another AI."] = False) -> Answer:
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
    wrong = _find(around, id)
    if wrong is None:
        return Answer({"id": id, "state": "fine", "did": call.say("doctor.did.nothing")}, Next("check_computer", {}, call.say("doctor.next.look_again")))
    mend = mend_for(wrong.trouble.code)
    if mend is None:
        raise wrong.trouble
    done = mend.work(around, wrong)
    if not done.later and _find(around.again(), id):
        raise Trouble("repair_did_not_hold", Repair("repair", {"id": id, "undo": True}), what=wrong.trouble.told(call.language)["say"])
    told = {"id": id, "state": _STATES[done.later], "did": call.say(f"doctor.did.{done.did}", **done.facts), **done.result}
    restart = Next("restart_comfyui", {}, call.say("doctor.next.restart")) if done.later == "restart" else None
    return Answer(told, done.next or restart or Next("check_computer", {}, call.say("doctor.next.look_again")))


def _find(around: Around, id: str) -> Wrong | None:
    looked = look_over(around.call, around)
    return next((one for one in looked.wrong if one.id == id), None)


def _for_page(call: Call, one: Wrong) -> dict[str, Any]:
    return {"id": one.id, "weight": one.weight, **one.trouble.told(call.language)}


def _in_words(call: Call, one: Wrong) -> str:
    """The same for an AI: the sentence, then what to call."""
    told = one.trouble.told(call.language)
    ways = [f"{way['do']}({', '.join(f'{name}={json.dumps(value, ensure_ascii=False)}' for name, value in way['with'].items())}): {way['say']}" for way in told["repairs"]]
    return " | ".join([told["say"], *ways])


def _fine(call: Call, looked: Looked) -> str:
    def named(ids: tuple[str, ...]) -> str:
        return call.say("doctor.and").join(call.say(f"doctor.check.{id}") for id in ids)

    said = [call.say("doctor.fine", checks=named(looked.fine))] if looked.fine else []
    if looked.unknown:
        said.append(call.say("doctor.unknown", checks=named(looked.unknown)))
    return " ".join(said)


def _first_repair(call: Call, wrong: tuple[Wrong, ...]) -> Next | None:
    for one in wrong:
        for way in one.trouble.told(call.language)["repairs"]:
            return Next(way["do"], way["with"], way["say"])
    return None
