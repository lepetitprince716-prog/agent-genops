from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ..hub import Repair, Trouble, places, requests, texts
from . import starting

if TYPE_CHECKING:
    from ..hub.client import Desk

Answer = dict[str, Any]


def wait(desk: Desk, request: str, patience: float, ask: Callable[[float], Answer]) -> Answer:
    """Wait for what came of a question to the person, also when their yes closes the ComfyUI that knows it, and until it is back."""
    until = time.monotonic() + patience
    while True:
        comfy = desk.running()
        if comfy:
            answer = ask(max(until - time.monotonic(), 0))
            if not _went(answer):
                return answer
        last = places.last_start()
        settled = requests.kept(last.places).get(request) if last else None
        if settled is None:
            return answer if comfy else ask(0)
        restarts = settled.answer and settled.answer["ok"] and "restarting" in settled.answer["result"]
        if not comfy and not restarts:
            return _told(requests.come_true(settled), desk.language)
        if restarts and starting.ours() is None:
            return {"ok": False, "trouble": Trouble("comfy_did_not_start", Repair("check_computer"), Repair("open_desk"), folder=last.folder).told(desk.language)}
        if time.monotonic() >= until:
            return {"ok": True, "result": {"restarting" if restarts else "closing": True}, "next": {"do": "wait", "with": {"id": request}, "say": texts.say(desk.language, "setup.next.back_soon") if restarts else ""}}
        time.sleep(0.3)


def _went(answer: Answer) -> bool:
    return bool(requests.COMES_TRUE.keys() & answer["result"]) if answer["ok"] else answer["trouble"]["code"] in ("comfy_went_away", "comfy_not_running")


def _told(settled: requests.Request, language: str) -> Answer:
    if settled.state == "no" or settled.answer is None:
        return {"ok": True, "result": {"person_said": "no", "say": texts.say(language, "hub.said_no")}, "next": None}
    if not settled.answer["ok"]:
        return settled.answer
    return {**settled.answer, "result": {"person_said": "yes", **settled.answer["result"]}}
