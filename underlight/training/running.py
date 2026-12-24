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
from ..models import missing, told_size
from . import allowing, card, state, trainers, ways, words
from .files import anew, link, write, write_json
from .recipes import Recipe, bases

ACTIVE = ("starting", "training", "waiting")
ROOM = 4_000_000_000


def _asks(call: Call, training: str = "", do: str = "start") -> dict[str, Any] | None:
    job = state.read(call, training)
    if do != "start" or job.run and job.run.state in (*ACTIVE, "done"):
        return None
    return whose(call, job)


def whose(call: Call, job: state.Training) -> dict[str, Any] | None:
    """What the person has to allow before this training or a try of it may begin."""
    described(job)
    return allowing.question(ready(call, job, state.folder(call, job.id)).copy, job.recipe["base"], call)


@operation(writes=True, offline=True, asks=_asks, asks_page=True)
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
    if do == "finish" and not job.run.versions:
        raise Trouble("training_nothing_learnt_yet", Repair("train_run", {"training": job.id}), name=job.name, step=job.run.save_every)
    if job.run.state in ACTIVE:
        order(place, "pause")
        job = until(place, lambda run: run.state not in ACTIVE, 40)
    if do == "finish" and job.run.state not in ACTIVE:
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
    """Where it stands, and what was given up because the card was too small."""
    return " ".join(filter(None, (_stands(call, run), eased(call, run) if run.state != "failed" else "")))


def eased(call: Call, run: state.Run) -> str:
    what = state.given_up(run.eased)
    return call.say("training.eased", what=what) if what else ""


def _stands(call: Call, run: state.Run) -> str:
    anew = not run.learnt and run.why != "new"
    if run.state == "waiting":
        return call.say(f"training.run.waiting.{run.why}{'' if not run.lost else '.anew' if anew else '.lost'}", who=call.say("training.someone") if run.who in ("", "?") else run.who, saved=run.resume_step, lost=run.lost)
    if run.state == "paused":
        return call.say(f"training.run.paused.{'anew' if anew else 'lost' if run.lost else run.why or 'person'}", step=run.step, saved=run.resume_step, lost=run.lost)
    if run.state == "training":
        minutes = (run.total - run.step) * run.seconds_per_step / 60
        return call.say("training.run.training", minutes=max(1, round(minutes))) if minutes else call.say("training.run.measuring")
    return call.say(f"training.run.{'preparing' if run.state == 'starting' and run.why == 'preparing' else run.state}")


def _start(call: Call, job: state.Training, place: Path) -> Answer:
    described(job)
    if job.run and job.run.rehearsal and not card.practising():
        raise Trouble("training_was_rehearsal", Repair("train_again", {"training": job.id}), name=job.name)
    if job.run and job.run.state in ("training", "starting", "done"):
        return standing(call, job)
    if job.run and job.run.state == "waiting":
        order(place, "go")
        return standing(call, until(place, lambda run: run.state != "waiting", 20))
    recipe = Recipe(**job.recipe)
    way = ready(call, job, place)
    if job.run is None:
        job = _prepare(job, recipe, way.about.name, place)
    # Written anew at every start: the models or the trainer may lie somewhere else by now.
    plan = ways.plan(call, job, way.copy, job.run, _shows(recipe, job.aim, job.run.card_gb, job.trigger))
    launch(call, job, place, way.copy, plan)
    job = until(place, lambda run: run.state != "paused", 15)
    _follow(call, job)
    told, without = standing(call, job), ways.goes_without(call, job, way)
    return replace(told, result={**told.result, "say": f"{told.result['say']} {without}".strip()})


def described(job: state.Training) -> None:
    if job.stage in ("check", "describe"):
        step = {"check": "train_check", "describe": "train_words"}[job.stage]
        raise Trouble("training_not_ready", Repair(step, {"training": job.id}), name=job.name)


def ready(call: Call, job: state.Training, place: Path) -> ways.Way:
    """Everything that can be known to be wrong before the card is touched."""
    way = ways.chosen(call, job)
    if way.copy is None:
        raise Trouble("training_trainer_missing", Repair("get_trainer", {"name": way.about.name}), name=way.name, size=told_size(way.bytes))
    if (bundle := bundle_of(job, way)) and (absent := missing(call, bundle)):
        raise Trouble("training_model_missing", Repair("get_ready", {"model": bundle}), files=", ".join(file["name"] for file in absent), size=told_size(sum(f["bytes"] for f in absent)))
    if folder := ways.folder_of(job, way):
        trainers.needed(call, folder)
    if card.is_taken(call.places.data):
        raise _taken(call, job)
    if shutil.disk_usage(place).free < ROOM:
        raise Trouble("training_disk_full", needs=str(round(ROOM / 1e9)))
    return way


def _taken(call: Call, job: state.Training) -> Trouble:
    """Who has the card. What another ComfyUI on this computer trains is nothing this one can lead to."""
    for other in state.recent(call):
        there = state.folder(call, other.id) / state.TRY
        run = state.load(there).run if (there / "job.json").is_file() else other.run
        if other.id != job.id and run and run.state in ("starting", "training"):
            minutes = round((run.total - run.step) * run.seconds_per_step / 60)
            left = {"text": "training.card.minutes", "minutes": max(1, minutes)} if run.step and run.seconds_per_step else {"text": "training.card.soon"}
            return Trouble("training_card_taken", Repair("train_status", {"training": other.id}), name=other.name, left=left)
    return Trouble("training_card_taken_elsewhere")


def bundle_of(job: state.Training, way: ways.Way) -> str:
    """The models this trainer starts from. Some bring their own, and a rehearsal needs none."""
    base = job.recipe["base"]
    return bases()[base]["bundle"] if set(way.about.bases[base].files) - {ways.FOLDER} and not card.practising() else ""


def _prepare(job: state.Training, recipe: Recipe, trainer: str, place: Path) -> state.Training:
    memory = card.memory()
    size = recipe.card(memory.total) if memory else 0
    if not size:
        raise Trouble("training_card_too_small", base=recipe.base, needs=recipe.smallest_card, has=round(memory.total / 1024) if memory else 0)
    lay_out(job, place)
    steps, apart = recipe.steps(job.a_look, ways.values_of(job, trainer, size))
    # An attempt that kept nothing may have left its folders, so the parts go on counting. What a try gave up need not be found out again.
    parts = max((int(path.name[4:]) for path in (place / "run").glob("part*")), default=0)
    found = {"eased": tuple(job.tried["eased"]), "rung": job.tried["rung"]} if job.tried else {}
    return state.change(place, lambda now: replace(now, run=state.Run(total=steps, save_every=apart, card_gb=size, part=parts, card=ways.card_name(), rehearsal=card.practising(), state="paused", why="new", **found)))


def lay_out(job: state.Training, place: Path) -> None:
    """The pictures with their descriptions, the way every trainer reads them. What a try or an earlier attempt left there may be of pictures, words or sizes that count no longer."""
    folder = place / "run" / "pictures"
    anew(folder)
    shutil.rmtree(place / "run" / "prepared", ignore_errors=True)
    for picture in job.kept_pictures:
        for again in range(job.turns(picture)):
            file = folder / (f"{Path(picture.file).stem}-{again + 1}{Path(picture.file).suffix}" if again else picture.file)
            link(place / "pictures" / picture.file, file)
            write(file.with_suffix(".txt"), words.finished(picture.words, job.recipe["words"]["form"], job.trigger))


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


def order(place: Path, do: str, who: str = "") -> None:
    write_json(place / "run" / "order.json", {"do": do, "who": who, "at": time.time()})


def launch(call: Call, job: state.Training, place: Path, copy: trainers.copies.Copy, plan: trainers.Plan) -> None:
    """A process of its own that outlives this one, ComfyUI and the chat. Nothing else starts a trainer."""
    allowing.gate(call, copy, job.recipe["base"], job.id)
    write_json(place / "run" / "plan.json", asdict(plan))
    state.change_run(place, state="paused", trouble=None)
    order(place, "")
    command = [sys.executable, "-B", "-s", str(Path(__file__).with_name("keeper.py")), str(place), call.comfy.url if call.comfy else "", str(call.places.data)]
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


def until(place: Path, ready: Any, seconds: float) -> state.Training:
    until = time.monotonic() + seconds
    while not ready((job := state.load(place)).run) and time.monotonic() < until:
        time.sleep(0.3)
    return job


def wait(call: Call, job: state.Training, seconds: float) -> state.Training:
    """Until something changes that a person would want to hear, or the time is over."""
    _follow(call, job)
    before = (job.run.state, len(job.run.versions))
    return until(state.folder(call, job.id), lambda run: (run.state, len(run.versions)) != before, seconds)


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
        place = state.folder(call, job.id)
        if (place / state.TRY / "job.json").is_file() and state.load(place / state.TRY).run.state in ("starting", "training"):
            place, job = place / state.TRY, state.load(place / state.TRY)
        if job.run and job.run.state in ("starting", "training"):
            order(place, "aside")
            if until(place, lambda run: run.state not in ("starting", "training"), 35).run.state in ("starting", "training"):
                raise Trouble("training_has_the_card", Repair("train_run", {"training": job.id, "do": "pause"}), name=job.name)
