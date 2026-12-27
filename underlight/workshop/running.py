"""The steps of a card one after the other. Each is a version on the sheet; the next begins when the one before is finished, also after a restart."""
from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..cards import drawing, shelf
from ..hub import Call, Trouble, events, jobs, places, sheets, tasks

log = logging.getLogger("underlight")
BY_HAND = {"mark"}
"""What belongs to one picture only and has to be done again for the next."""
_PATIENCE = 3600
_turn = threading.RLock()
one_step: ContextVar[bool] = ContextVar("one_step", default=False)
"""Set while a card draws one of its steps, so that it does not begin all of them again."""


@contextmanager
def alone() -> Iterator[None]:
    before = one_step.set(True)
    try:
        yield
    finally:
        one_step.reset(before)


def begin(call: Call, sheet: str, card: str, version: str, more: dict[str, dict[str, Any]]) -> None:
    with _turn:
        _keep(call, sheet, {"card": card, "at": 0, "version": version, "more": more})
        jobs.expect(sheet, True)
    if sheets.read(call, sheet).version(version).state == "done":  # it was quicker than we are
        hear(call, sheet, version)


@jobs.after
def hear(call: Call, sheet: str, version: str) -> None:
    """A version is finished. If a card is at work on its sheet and this was its step, the next one begins."""
    with _turn:
        run = of(call, sheet)
        if run is None or run["card"] not in shelf.cards():
            return
        steps, its = shelf.card(run["card"]).steps, sheets.read(call, sheet).version(version)
        waited = run.get("waits") and its.card == steps[run["at"]]["card"]
        if run["version"] != version and not waited:
            return
        _go(call, sheet, {**run, "version": version, "at": run["at"] + 1})


def skip(call: Call, sheet: str) -> bool:
    """The step that waits for a hand is left out this time."""
    with _turn:
        run = of(call, sheet)
        if run is None or not run.get("waits") and not run.get("trouble"):
            return False
        _go(call, sheet, {**run, "at": run["at"] + 1})
        return True


def end(call: Call, sheet: str) -> None:
    with _turn:
        jobs.expect(sheet, False)
        if of(call, sheet):
            _keep(call, sheet, None)
            _tell(call, sheet, None, "")


def of(call: Call, sheet: str) -> dict[str, Any] | None:
    try:
        return places.read(_file(call, sheet))
    except (OSError, ValueError):
        return None


def told(call: Call, sheet: str) -> dict[str, Any] | None:
    """How far a card is on a sheet, for a page."""
    run = of(call, sheet)
    if run is None or run["card"] not in shelf.cards():
        return None
    card = shelf.card(run["card"])
    step = card.steps[run["at"]]
    return {
        "card": card.id, "name": call.say(f"card.{card.id}.name"), "at": run["at"] + 1, "of": len(card.steps), "step": call.say(f"card.{step['card']}.name"),
        "waits": run.get("waits", ""), "idea": step.get("idea", ""), "does": step["card"], "model": step["model"], "trouble": run.get("trouble"),
    }


def _go(call: Call, sheet: str, run: dict[str, Any]) -> None:
    run = {name: value for name, value in run.items() if name not in ("waits", "trouble")}
    card = shelf.card(run["card"])
    if run["at"] >= len(card.steps):
        _keep(call, sheet, None)
        _tell(call, sheet, None, call.say("workshop.steps.done", card=card.id))
        jobs.expect(sheet, False)
        return
    from . import steps as steps_of

    step, more = card.steps[run["at"]], run["more"].get(str(run["at"]), {})
    if by_hand := [name for name in step.get("hand", ()) if name not in more]:
        _keep(call, sheet, {**run, "waits": by_hand[0]})
        _tell(call, sheet, told(call, sheet), call.say("workshop.steps.waits", number=run["at"] + 1, of=len(card.steps), card=step["card"], prompt=json.dumps(step.get("prompt") or step.get("idea", ""), ensure_ascii=False), sheet=json.dumps(sheet)))
        jobs.expect(sheet, False)
        return
    jobs.expect(sheet, True)
    try:
        with alone():
            said = sheets.read(call, sheet).version(run["version"])
            words = {name: step.get(name, "") if step.get("idea") else getattr(said, name) for name in ("idea", "prompt", "added", "written_by")}
            if "poster" in more:  # another title than the one the step was kept with
                words = dict.fromkeys(words, "") | {"idea": steps_of.title_of(more["poster"]["words"])}
            answer = drawing.draw(call, {**words, "card": step["card"], "model": step["model"], "settings": {**step["settings"], **more}, "sheet": sheet}, ())
        _keep(call, sheet, {**run, "version": answer.result["version"]})
        events.tell("steps", sheet=sheet, steps=told(call, sheet))
    except Exception as error:
        trouble = error if isinstance(error, Trouble) else Trouble("our_fault", operation="make", detail=f"{type(error).__name__}: {error}")
        if trouble is not error:
            log.exception("a step of %s failed", card.id)
        _keep(call, sheet, {**run, "trouble": trouble.told(call.language)})
        _comes_by_itself(call, sheet, trouble)
        _tell(call, sheet, told(call, sheet), f"{call.say('workshop.steps.stuck', number=run['at'] + 1, of=len(card.steps))} {trouble.told('en')['say']}")
        jobs.expect(sheet, False)


def _comes_by_itself(call: Call, sheet: str, trouble: Trouble) -> None:
    """Typefaces or a model may still be on their way. The step begins when they are there."""
    task = next((repair.given.get("id", "") for repair in trouble.repairs if repair.do == "wait"), "")
    if not task.startswith("t-"):
        return

    def wait() -> None:
        tasks.wait(task, _PATIENCE)
        with _turn:
            run = of(call, sheet)
            if run and run.get("trouble") and tasks.read(task).state == "done":
                _go(call, sheet, run)

    threading.Thread(target=wait, name="underlight step waits", daemon=True).start()


def _tell(call: Call, sheet: str, run: dict[str, Any] | None, note: str) -> None:
    sheets.update(call, sheet, lambda paper: replace(paper, note=note))
    events.tell("steps", sheet=sheet, steps=run)


def _keep(call: Call, sheet: str, run: dict[str, Any] | None) -> None:
    path = _file(call, sheet)
    if run is None:
        path.replace(path.with_suffix(".over"))
    else:
        places.write(path, json.dumps(run, ensure_ascii=False, indent=1))


def _file(call: Call, sheet: str) -> Path:
    return call.places.data / "steps" / f"{sheet}.json"
