from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, Next, operation, tasks
from . import running, state, words
from .checking import copying
from .describing import describing

_LONGEST = 40


@operation(offline=True)
def train_status(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    wait: Annotated[bool, "Wait up to 40 seconds for news instead of answering at once."] = False,
) -> Answer:
    """How a training stands and what comes next. Every training is kept on this computer and goes on from where it was, also after a restart."""
    training = training or next((job.id for job in state.recent(call)), "")
    if (task := copying(training)) or (task := describing(training)):
        if wait:
            task = tasks.wait(task.id, _LONGEST)
        if task.state == "running":
            say = "training.next.copying" if task.kind == "training_pictures" else "training.next.describing"
            return Answer({"training": training, "done": task.done, "of": task.total}, Next("train_status", {"training": training, "wait": True}, call.say(say)))
    job = state.read(call, training)
    if job.stage == "train" and job.run and job.run.why != "new":
        if wait and job.run.state in running.ACTIVE:
            job = running.wait(call, job, _LONGEST)
        told = running.standing(call, job)
        return told if wait or call.door == "page" else replace(told, result={**told.result, "guide": words.guide("watching")})
    kept = job.kept_pictures
    told: dict[str, Any] = {
        "training": job.id, "name": job.name, "aim": job.aim, "base": call.say(f"training.base.{job.recipe['base']}"), "stage": job.stage,
        "kept": len(kept), "described": sum(1 for p in kept if p.words), "trigger": job.trigger, "kept_as": job.kept and job.kept["file"], **state.page(call, job.id), **running.rehearsed(call, job),
    }
    do = {"check": "train_check", "describe": "train_words", "train": "train_run", "compare": "train_compare", "keep": "train_keep", "kept": "make"}[job.stage]
    given = {} if do == "make" else {"training": job.id}
    return Answer(told, Next(do, given, call.say(f"training.stage.{job.stage}")))


@operation(offline=True)
def list_trainings(call: Call) -> Answer:
    """The trainings on this computer, the last one first."""
    found = [{"training": job.id, "name": job.name, "aim": job.aim, "stage": job.stage, "state": job.run.state if job.run else "", "kept": len(job.kept_pictures), "changed_at": job.changed_at} for job in state.recent(call)]
    return Answer({"trainings": found}, Next("train_status", {"training": found[0]["training"]}, call.say("training.next.look")) if found else Next("train_pictures", {}, call.say("training.next.choose")))

