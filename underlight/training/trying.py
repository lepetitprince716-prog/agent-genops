"""A few steps, only to measure: how long it will take, how much of the card, and whether the file that comes out is one."""
from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation
from . import card, layers, running, state, ways
from .files import anew, read_json
from .recipes import Recipe

_STEPS = 25


def _asks(call: Call, training: str = "", again: bool = False) -> dict[str, Any] | None:
    job = state.read(call, training)
    there = state.folder(call, job.id) / state.TRY
    now = state.load(there).run if (there / "job.json").is_file() else None
    if job.run and (job.run.state != "failed" or job.run.versions) or now and now.state != "paused" or now is None and job.tried and not again:
        return None
    return running.whose(call, job)


@operation(writes=True, offline=True, asks=_asks, asks_page=True)
def train_try(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    again: Annotated[bool, "Measure once more, although it was measured with these values already."] = False,
) -> Answer:
    """Let it learn for 25 steps, to tell the minutes and the memory of the whole training before it begins. Nothing is kept. It takes a few minutes; call it again to hear how it went. Nobody has to: a training fits itself to the card anyway."""
    job = state.read(call, training)
    place, there = state.folder(call, job.id), state.folder(call, job.id) / state.TRY
    if job.run and job.run.state in running.ACTIVE:
        return running.standing(call, job)
    if job.run and (job.run.state != "failed" or job.run.versions):
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    running.described(job)
    now = state.load(there).run if (there / "job.json").is_file() else None
    if now is None and job.tried and not again:
        return told(call, job)
    if now is None or now.state == "paused":
        _begin(call, job, place, there)
    now = running.until(there, lambda run: run.state not in running.ACTIVE, 0 if call.door == "page" else 35).run
    if now.state in running.ACTIVE:
        return Answer({"training": job.id, "state": now.state, "step": now.step, "of": now.total, "say": running.sentence(call, now)}, Next("train_try", {"training": job.id}, call.say("training.next.try")))
    if now.state == "failed":
        # Its folder stays for whoever wants to read the log; the next try begins anew.
        (there / "job.json").replace(there / "failed.json")
        raise Trouble.again(now.trouble)
    job = state.change(place, lambda old: replace(old, tried=_found(there, now)))
    shutil.rmtree(there, ignore_errors=True)
    return told(call, job)


def _begin(call: Call, job: state.Training, place: Path, there: Path) -> None:
    way = running.ready(call, job, place)
    size = Recipe(**job.recipe).card(memory.total) if (memory := card.memory()) else 0
    if not size:
        raise Trouble("training_card_too_small", base=job.recipe["base"], needs=Recipe(**job.recipe).smallest_card, has=round(memory.total / 1024) if memory else 0)
    before = read_json(there / "failed.json") or {"run": {}}
    running.lay_out(job, place)
    run = state.Run(_STEPS, _STEPS, size, state="paused", card=ways.card_name(), rehearsal=card.practising(), why="new", failed_at=before["run"].get("failed_at", -1))
    anew(there)
    state.save(there, replace(job, run=run, tried=None))
    running.launch(call, job, there, way.copy, ways.plan(call, replace(job, tried=None), way.copy, run))
    running.until(there, lambda run: run.state != "paused", 15)


def _found(there: Path, run: state.Run) -> dict[str, Any]:
    pairs, empty = layers.pairs(there / run.versions[-1].file)
    return {"seconds": run.seconds_per_step, "mib": run.mib, "eased": list(run.eased), "rung": run.rung, "pairs": pairs, "empty": empty}


def told(call: Call, job: state.Training) -> Answer:
    found, who = job.tried, ways.first(call, job).about
    now = ways.values_of(job, who.name)
    steps, _ = Recipe(**job.recipe).steps(job.a_look, now)
    minutes, gb = max(1, round(steps * found["seconds"] / 60)), round(found["mib"] / 1024, 1)
    expected = who.bases[job.recipe["base"]].pairs.get(now.get("network", "lora"), 0)
    odd = not card.practising() and (found["empty"] > 0 or expected not in (0, found["pairs"]))
    say = [call.say("training.tried" if gb else "training.tried.minutes", minutes=minutes, gb=gb), running.eased(call, state.Run(1, 1, 1, eased=tuple(found["eased"])))]
    if odd:
        say.append(call.say("training.tried.odd", pairs=found["pairs"], expected=expected or "?", empty=found["empty"]))
    return Answer(
        {"training": job.id, "minutes": minutes, "seconds_per_step": found["seconds"], "gb": gb, "eased": found["eased"], "pairs": found["pairs"], "empty": found["empty"], "expected": expected, "good": not odd, "say": " ".join(filter(None, say)), **running.rehearsed(call)},
        Next("train_run", {"training": job.id}, call.say("training.next.tried")),
    )
