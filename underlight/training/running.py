from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, tasks
from ..machine import computer
from ..models import catalogue, missing
from . import card, state, trainers, words
from .files import link, write, write_json
from .recipes import Recipe

ACTIVE = ("starting", "training", "waiting")
ROOM = 4_000_000_000


@operation(writes=True, offline=True)
def train_run(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    do: Annotated[Literal["start", "pause", "finish"], "start: begin, or go on after a pause. pause: save, end the trainer and give the graphics card back. finish: be content with what has been learnt so far and compare it."] = "start",
) -> Answer:
    """Fourth step: train. It runs by itself, also when this chat or ComfyUI is closed. It steps aside when the person draws or starts a game, and goes on when the card is free again."""
    job = state.read(call, training)
    place = state.folder(call, job.id)
    if do == "start":
        return _start(call, job, place)
    if job.run is None:
        raise Trouble("training_not_started", Repair("train_run", {"training": job.id}), name=job.name)
    if job.run.state in ACTIVE:
        order(place, "pause")
        job = _until(place, lambda run: run.state not in ACTIVE, 40)
    if do == "finish" and job.run.state not in ACTIVE:
        if not job.run.versions:
            raise Trouble("training_nothing_learnt_yet", Repair("train_run", {"training": job.id}), name=job.name, step=job.run.save_every)
        job = state.change_run(place, state="done")
    return standing(call, job)


def standing(call: Call, job: state.Training) -> Answer:
    """How far the training is, in numbers and in one sentence."""
    run = job.run
    told: dict[str, Any] = {"training": job.id, "name": job.name, "state": run.state, "step": run.step, "of": run.total, "versions": [v.id for v in run.versions], "say": sentence(call, run), **rehearsed(call, job)}
    if run.state == "training" and run.seconds_per_step:
        told["minutes_left"] = round((run.total - run.step) * run.seconds_per_step / 60, 1)
    if run.state == "failed":
        raise Trouble.again(run.trouble)
    if run.state == "done":
        return Answer(told, Next("train_compare", {"training": job.id}, call.say("training.next.compare")))
    if run.state == "paused":
        return Answer(told, Next("train_run", {"training": job.id}, call.say("training.next.go_on")))
    return Answer(told, Next("train_status", {"training": job.id, "wait": True}, call.say("training.next.training")))


def rehearsed(call: Call, job: state.Training | None = None) -> dict[str, str]:
    """One plain line for every answer as long as a stand-in takes the trainer's place, so that nobody takes it for a training."""
    return {"rehearsal": call.say("training.rehearsal")} if card.practising() or job and job.run and job.run.rehearsal else {}


def sentence(call: Call, run: state.Run) -> str:
    if run.state == "waiting":
        return call.say(f"training.run.waiting.{run.why}", who=call.say("training.someone") if run.who in ("", "?") else run.who)
    if run.state == "paused":
        return call.say(f"training.run.paused.{run.why or 'person'}", step=run.step, saved=run.resume_step)
    if run.state == "training":
        minutes = (run.total - run.step) * run.seconds_per_step / 60
        return call.say("training.run.training", minutes=max(1, round(minutes))) if minutes else call.say("training.run.measuring")
    return call.say(f"training.run.{run.state}")


def _start(call: Call, job: state.Training, place: Path) -> Answer:
    if job.stage in ("check", "describe"):
        step = {"check": "train_check", "describe": "train_words"}[job.stage]
        raise Trouble("training_not_ready", Repair(step, {"training": job.id}), name=job.name)
    if job.run and job.run.rehearsal and not card.practising():
        raise Trouble("training_was_rehearsal", Repair("train_again", {"training": job.id}), name=job.name)
    if job.run and job.run.state in ("training", "starting", "done"):
        return standing(call, job)
    if job.run and job.run.state == "waiting":
        order(place, "go")
        return standing(call, _until(place, lambda run: run.state != "waiting", 20))
    recipe = Recipe(**job.recipe)
    folder = _ready(call, recipe, place)
    if job.run is None:
        job = _prepare(job, recipe, place)
    # Written anew at every start: the models or the trainer may lie somewhere else by now.
    write_json(place / "run" / "plan.json", asdict(plan_for(call, recipe, folder, job.trigger or job.id, job.run, _shows(recipe, job.aim, job.run.card_gb, job.trigger))))
    state.change_run(place, state="paused", trouble=None)
    _launch(call, place)
    job = _until(place, lambda run: run.state != "paused", 15)
    _follow(call, job)
    return standing(call, job)


def _ready(call: Call, recipe: Recipe, place: Path) -> Path:
    """Everything that can be known to be wrong before the card is touched."""
    folder = trainers.PRACTICE if card.practising() else trainers.needed(call, recipe.trainer)
    if recipe.bundle and not card.practising() and (absent := missing(call, recipe.bundle)):
        raise Trouble("training_model_missing", Repair("get_ready", {"model": recipe.bundle}), files=", ".join(file["name"] for file in absent), size=round(sum(f["bytes"] for f in absent) / 1e9, 1))
    if card.is_taken(call.places.data):
        raise Trouble("training_card_taken")
    if shutil.disk_usage(place).free < ROOM:
        raise Trouble("training_disk_full", needs=str(round(ROOM / 1e9)))
    return folder


def _prepare(job: state.Training, recipe: Recipe, place: Path) -> state.Training:
    memory = card.memory()
    size = recipe.card(memory.total) if memory else 0
    if not size:
        raise Trouble("training_card_too_small", base=recipe.base, needs=recipe.smallest_card, has=round(memory.total / 1024) if memory else 0)
    for picture in job.kept_pictures:
        file = place / "run" / "pictures" / picture.file
        if not file.exists():
            link(place / "pictures" / picture.file, file)
        write(file.with_suffix(".txt"), words.finished(picture.words, recipe.words["form"], job.trigger))
    steps, apart = recipe.steps(len(job.kept_pictures))
    return state.change(place, lambda now: replace(now, run=state.Run(total=steps, save_every=apart, card_gb=size, card=card_name(), rehearsal=card.practising(), state="paused", why="new")))


def card_name() -> str:
    """Empty in a rehearsal: no card is at work there."""
    return "" if card.practising() else computer().card.removeprefix("NVIDIA ").removeprefix("GeForce ")


def seconds_per_step(call: Call, recipe: Recipe, card_gb: int) -> tuple[float, bool]:
    """How long one step takes, and whether this computer measured it itself. Another card's time is not told: 0."""
    here = card_name()
    for job in state.recent(call):
        if job.run and job.run.seconds_per_step and not job.run.rehearsal and (job.recipe["id"], job.run.card_gb, job.run.card) == (recipe.id, card_gb, here):
            return job.run.seconds_per_step, True
    known = recipe.cards[str(card_gb)].get("seconds", {})
    return next((seconds for name, seconds in known.items() if here.endswith(name)), 0), False


def _shows(recipe: Recipe, aim: str, card_gb: int, trigger: str) -> list[dict[str, Any]]:
    side = recipe.cards[str(card_gb)].get("shows")
    if not side or not recipe.shows:
        return []
    idea = next(idea for idea in ideas(aim) if idea["id"] == recipe.shows["idea"])
    drawn = {name: value for name, value in recipe.shows.items() if name != "idea"}
    return [{"prompt": words.finished(idea[recipe.words["form"]], recipe.words["form"], trigger), "width": side, "height": side, "seed": idea["seed"], **drawn}]


def ideas(aim: str) -> list[dict[str, Any]]:
    """What is drawn to see whether something was learnt. None of it is in the person's pictures."""
    return json.loads(Path(__file__).with_name("ideas.json").read_text(encoding="utf-8"))[aim]


def plan_for(call: Call, recipe: Recipe, folder: Path, title: str, run: state.Run, shows: list[dict[str, Any]] | None = None, device: Literal["cuda", "cpu"] = "cuda") -> trainers.Plan:
    practice, chosen = folder == trainers.PRACTICE, recipe.cards[str(run.card_gb)]
    files = {key: _model_path(call, catalogue()["files"][file]["name"], practice) for key, file in recipe.files.items()} or {"model": str(folder / "model")}
    return trainers.Plan(
        recipe=recipe.told(), python=sys.executable if practice else str(trainers.python_of(folder)), source=str(folder if practice else folder / "source"), files=files, title=title,
        total=run.total, save_every=run.save_every, settings={**recipe.settings, **chosen.get("settings", {})}, resolution=chosen["resolution"], shows=shows or [], device=device, practice=practice,
    )


def _model_path(call: Call, name: str, practice: bool) -> str:
    folders = {folder for found in call.places.models.values() for folder in found if folder.is_dir()}
    found = next((path for folder in sorted(folders) for path in folder.rglob(name)), None)
    if found is None and not practice:
        raise Trouble("training_model_missing", Repair("get_ready"), files=name, size="?")
    return str(found or name)


def order(place: Path, do: str, who: str = "") -> None:
    write_json(place / "run" / "order.json", {"do": do, "who": who, "at": time.time()})


def _launch(call: Call, place: Path) -> None:
    """A process of its own that outlives this one, ComfyUI and the chat."""
    (place / "run").mkdir(exist_ok=True)
    order(place, "")
    command = [sys.executable, "-B", "-s", str(Path(__file__).with_name("keeper.py")), str(place), call.comfy.url if call.comfy else ""]
    log = open(place / "run" / "keeper.txt", "ab")
    known = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "cwd": place, "env": {**os.environ, "PYTHONUTF8": "1"}}
    if os.name == "nt":
        apart = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(command, creationflags=apart | subprocess.CREATE_BREAKAWAY_FROM_JOB, **known)
        except OSError:
            subprocess.Popen(command, creationflags=apart, **known)
    else:
        subprocess.Popen(command, start_new_session=True, **known)
    log.close()


def _until(place: Path, ready: Any, seconds: float) -> state.Training:
    until = time.monotonic() + seconds
    while not ready((job := state.load(place)).run) and time.monotonic() < until:
        time.sleep(0.3)
    return job


def wait(call: Call, job: state.Training, seconds: float) -> state.Training:
    """Until something changes that a person would want to hear, or the time is over."""
    _follow(call, job)
    before = (job.run.state, len(job.run.versions))
    return _until(state.folder(call, job.id), lambda run: (run.state, len(run.versions)) != before, seconds)


def _follow(call: Call, job: state.Training) -> None:
    """Shows the training among the desk's tasks while ComfyUI runs."""
    if call.comfy is None or job.run is None or job.run.state not in ACTIVE:
        return
    if any(task.state == "running" and task.facts["training"] == job.id for task in tasks.recent("training")):
        return
    place = state.folder(call, job.id)

    def follow(progress: tasks.Progress) -> dict[str, Any]:
        while (now := state.load(place)).run.state in ACTIVE:
            try:
                progress.at(now.run.step, state=now.run.state, say=sentence(call, now.run))
            except tasks.Stopped:
                order(place, "pause")
                raise
            time.sleep(1.5)
        if now.run.state == "failed":
            raise Trouble.again(now.run.trouble)
        return {"training": job.id, "state": now.run.state}

    tasks.start(call, "training", follow, total=job.run.total, unit="steps", training=job.id, name=job.name)


@jobs.before
def make_room(call: Call) -> None:
    """The person draws: a training on the card saves and lets go first."""
    for job in state.recent(call)[:3]:
        if job.run and job.run.state in ("starting", "training"):
            place = state.folder(call, job.id)
            order(place, "aside")
            if _until(place, lambda run: run.state not in ("starting", "training"), 35).run.state in ("starting", "training"):
                raise Trouble("training_has_the_card", Repair("train_run", {"training": job.id, "do": "pause"}), name=job.name)
