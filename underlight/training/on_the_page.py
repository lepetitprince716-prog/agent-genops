from __future__ import annotations

import os
import re
import shutil
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Repair, Trouble, operation, settings, tasks
from ..models import missing
from . import card, checking, choosing, comparing, describing, running, state, trainers, words
from .files import link
from .recipes import Recipe, choose, recipes


@operation(doors=("page",), offline=True)
def open_training(
    call: Call,
    training: Annotated[str, "Which training. Empty: the one last worked on."] = "",
    known: Annotated[str, "What the last answer called `mark`. When nothing has happened since, the answer is short."] = "",
    blank: Annotated[bool, "A new one is wanted."] = False,
) -> Answer:
    """Everything the training page shows, in one answer."""
    jobs = state.recent(call)
    job = None if blank else next((job for job in jobs if job.id == training), None) or (state.read(call, training) if training else jobs[0] if jobs else None)
    busy = _busy(job) if job else None
    mark = f"{job.changed_at} {(state.folder(call, job.id) / 'job.json').stat().st_mtime_ns} {job.run and job.run.state} {busy}" if job else "blank"
    if known and known == mark:
        return Answer({"same": True})
    told: dict[str, Any] = {"mark": mark, "language": settings.language(call), **running.rehearsed(call, job), "others": [{"id": other.id, "name": other.name, "stage": other.stage, "at": other.changed_at} for other in jobs]}
    if job is None:
        return Answer({**told, "cannot": _cannot(call), "wanted": {aim: next(recipe.pictures for recipe in recipes().values() if recipe.aim == aim) for aim in ("style", "character")}})
    place = state.folder(call, job.id)
    pictures = [_picture(call, job, picture) for picture in job.pictures]
    there = {picture.number for picture in job.pictures}
    kept, wanted = len(job.kept_pictures), job.recipe["pictures"]
    amount = "none" if not kept else "few" if kept < wanted["fewest"] else "some" if kept < wanted["enough"] else "enough"
    return Answer({
        **told, "id": job.id, "name": job.name, "aim": job.aim, "stage": job.stage, "busy": busy, "trouble": _went_wrong(job), "pictures": pictures, "kept": kept, "amount": call.say(f"training.amount.{job.aim}.{amount}", kept=kept, **wanted),
        "doubts": [{"number": f.number, "code": f.code, "like": f.like, "why": call.say(f"training.found.{f.code}", like=f.like)} for f in _findings(place, job) if f.number in there and (not f.like or f.like in there)],
        "refused": [{"file": Path(r["source"]).name, "why": call.say(f"training.refused.{r['why']}")} for r in job.refused],
        "may_be_seen": job.may_be_seen, "shared": job.shared, "shared_means": job.shared_means, "describer": job.recipe["words"]["form"] == "tags", "notes": describing.notes(call, job, job.recipe["words"]["form"]),
        "run": _run(call, job), "before": _before(call, job) if job.stage == "train" else None,
        "comparison": _comparison(call, job, place, "comparison"), "strengths": _comparison(call, job, place, "strengths"),
        "base": call.say(f"training.base.{job.recipe['base']}"), "terms": call.say(f"training.terms.{job.recipe['base']}"),
        "in_drawer": job.kept and {**job.kept, "wear": job.kept["file"].replace("/", os.sep), "choice": job.recipe["draws_with"].get("choice", "")},
    })


@operation(doors=("page",), writes=True)
def train_dropped(
    call: Call,
    batch: Annotated[str, "The pictures the page has just handed over."],
    name: Annotated[str, "What the person calls it."] = "",
    aim: Annotated[Literal["style", "character"], "What is to be learnt."] = "style",
    training: Annotated[str, "Add them to this one."] = "",
) -> Answer:
    """Begin a training with pictures that were dropped onto the page, or add them to one."""
    if not batch.isalnum():
        raise Trouble("training_no_folder", given=batch)
    folder = state.home(call) / choosing.INCOMING / batch
    job = state.read(call, training) if training else None
    choosing.clear_away(folder.parent)
    return choosing.train_pictures(call, str(folder), job.name if job else name.strip() or call.say("training.page.unnamed"), job.aim if job else aim, training=training)


@operation(doors=("page",), writes=True)
def train_let_see(call: Call, training: Annotated[str, "Which training."], yes: Annotated[bool, "Whether an AI outside this computer may look at its pictures."]) -> Answer:
    """Remember whether the person's AI may look at the pictures."""
    job = state.read(call, training)
    state.change(state.folder(call, job.id), lambda now: replace(now, may_be_seen=yes))
    return Answer({"may_be_seen": yes})


@operation(doors=("page",), writes=True, offline=True)
def train_call(call: Call, training: Annotated[str, "Which training."], name: Annotated[str, "What the person calls it now."]) -> Answer:
    """Give a training another name. A style that lies in the drawer keeps its own until it is put there again."""
    job = state.read(call, training)
    name = " ".join(name.split())[:60] or job.name
    state.change(state.folder(call, job.id), lambda now: replace(now, name=name))
    return Answer({"name": name})


@operation(doors=("page",), writes=True)
def change_words(call: Call, training: Annotated[str, "Which training."], number: Annotated[int, "Which picture."], text: Annotated[str, "What the person wrote."]) -> Answer:
    """Take over what the person wrote under a picture. In a language the model does not read it is kept as a wish for the AI."""
    job = state.read(call, training)
    if job.run:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    job.picture(number)
    form = job.recipe["words"]["form"]
    foreign = any(code == "language" for code, _ in words.faults(text, form))
    known = {"wish": " ".join(text.split())[:300]} if foreign else {"words": words.tidy(text, form), "written_by": "person", "means": "", "wish": ""}
    job = state.change(state.folder(call, job.id), lambda now: replace(now, pictures=tuple(replace(p, **known) if p.number == number else p for p in now.pictures)))
    return Answer(_picture(call, job, job.picture(number)))


@operation(writes=True)
def train_again(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    base: Annotated[str, "Another model to train for: anima, illustrious or moss. Leave empty to stay with the same."] = "",
) -> Answer:
    """One more attempt with the same pictures and descriptions, in a new training: add pictures, take some out or correct descriptions, then train again. Use it when a style was not learnt, and change one thing at a time."""
    old = state.read(call, training)
    memory = card.memory()
    if memory is None:
        raise Trouble("training_no_card", Repair("check_computer"))
    recipe = choose(old.aim, base or old.recipe["base"], memory.total)
    if not base and old.recipe["id"] == recipe.id:
        recipe = Recipe(**old.recipe)
    count = 2 + sum(job.name.startswith(f"{old.name} ") for job in state.recent(call))
    job = state.new(call, f"{old.name} {count}", old.aim, recipe.told(), recipe.trigger(old.trigger.lstrip("@")))
    here, there = state.folder(call, old.id), state.folder(call, job.id)
    for picture in old.pictures:
        link(here / "pictures" / picture.file, there / "pictures" / picture.file)
    if (here / "traits.json").is_file():
        shutil.copyfile(here / "traits.json", there / "traits.json")
    same_form = recipe.words["form"] == old.recipe["words"]["form"]
    pictures = old.pictures if same_form else tuple(replace(p, words="", written_by="", means="", wish="") for p in old.pictures)
    may_be_seen = old.may_be_seen
    if same_form and _wants_better_words(old):
        pictures = tuple(replace(p, words="", written_by="") if p.written_by == "describer" else p for p in pictures)
        may_be_seen = may_be_seen or None
    state.change(there, lambda now: replace(now, pictures=pictures, may_be_seen=may_be_seen, shared=old.shared, shared_means=old.shared_means))
    return Answer({"training": job.id, "name": job.name, "pictures": len(job.pictures)}, Next("train_check", {"training": job.id}, call.say("training.next.check")))


def _wants_better_words(old: state.Training) -> bool:
    """What the last comparison advised is what the next attempt begins with."""
    sheet = old.comparison
    return bool(sheet and sheet.answered and comparing.verdict(sheet)[2] == "not_learnt" and comparing.next_try(old) == "words")


@operation(doors=("page", "shell"), writes=True)
def train_recipe(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    change: Annotated[dict[str, Any], 'New values by name, for example {"looks": 20}. Only before the first step.'] = {},
) -> Answer:
    """Every setting of a training with its reason, beside the values of the recipe as it is shipped, and change some of them."""
    job = state.read(call, training)
    if change and job.run:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    if change:
        job = state.change(state.folder(call, job.id), lambda now: replace(now, recipe=_changed(now.recipe, change)))
    shipped = recipes().get(job.recipe["id"])
    size = job.run.card_gb if job.run else _card_size(Recipe(**job.recipe))
    rows = []
    usually = dict(_settings(shipped.told(), size)) if shipped else {}
    for name, value in _settings(job.recipe, size):
        least, most = _MAY_CHANGE.get(name, (None, None))
        rows.append({"name": name, "is": _KNOWN_AS.get(name, name), "value": value, "shipped": usually.get(name), "why": call.say(f"training.why.{name}"), **({"least": least, "most": most} if least is not None and not job.run else {})})
    steps, apart = Recipe(**job.recipe).steps(max(1, len(job.kept_pictures)))
    return Answer({"training": job.id, "rows": rows, "steps": steps, "save_every": apart, "pictures": len(job.kept_pictures), "from": call.say(f"training.from.{job.recipe['id']}"), "can_change": job.run is None})


# the four that are ours, under the names other trainers use
_KNOWN_AS = {"looks": "epochs", "save_after_looks": "save_every_n_epochs", "together": "batch_size", "gather": "gradient_accumulation_steps"}
_MAY_CHANGE = {"looks": (4, 200), "save_after_looks": (1, 50), "resolution": (512, 1280), "network_dim": (4, 128), "network_alpha": (1, 128), "learning_rate": (0.000001, 0.001)}


def _settings(recipe: dict[str, Any], size: int) -> list[tuple[str, Any]]:
    own = recipe["cards"].get(str(size)) or next(iter(recipe["cards"].values()))
    top = [(name, recipe[name]) for name in ("looks", "save_after_looks", "together", "gather")]
    return [*top, ("resolution", own["resolution"]), *recipe["settings"].items(), *recipe["data"].items()]


def _changed(recipe: dict[str, Any], change: dict[str, Any]) -> dict[str, Any]:
    for name, value in change.items():
        least, most = _MAY_CHANGE.get(name, (None, None))
        if least is None or name.startswith("network_") and name not in recipe["settings"]:
            raise Trouble("training_no_such_setting", given=name, known=", ".join(_MAY_CHANGE))
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not least <= value <= most:
            raise Trouble("training_setting_range", name=name, least=f"{least:g}", most=f"{most:g}", given=str(value)[:20])
        value = value if name == "learning_rate" else round(value)
        if name == "resolution":
            value = round(value / 64) * 64
            recipe = {**recipe, "cards": {size: {**own, "resolution": value} for size, own in recipe["cards"].items()}}
        elif name in ("looks", "save_after_looks"):
            recipe = {**recipe, name: value}
        else:
            recipe = {**recipe, "settings": {**recipe["settings"], name: value}}
    return recipe


def _card_size(recipe: Recipe) -> int:
    memory = card.memory()
    return recipe.card(memory.total) if memory else 0


def _cannot(call: Call) -> dict[str, Any] | None:
    """Told before anybody gathers pictures for nothing."""
    try:
        choosing.recipe_for(call, "style", "")
    except Trouble as trouble:
        return trouble.told(call.language)
    return None


def _busy(job: state.Training) -> dict[str, Any] | None:
    task = checking.copying(job.id) or describing.describing(job.id) or comparing.drawing(job.id)
    fetching = next((task for task in tasks.recent() if task.kind in ("training_trainer", "download") and task.state == "running"), None)
    task = task or (fetching if job.stage in ("describe", "train") else None)
    return task and {"kind": task.kind, "task": task.id, "done": task.done, "total": task.total, "said": task.facts.get("said")}


def _went_wrong(job: state.Training) -> dict[str, Any] | None:
    """What the last work on this training ended with, or the last download it waits for. How the trainer ended stands in the run."""
    last = next((task for task in tasks.recent() if task.kind != "training" and (task.facts.get("training") == job.id or _fetches_for(job, task))), None)
    return last.trouble if last and last.state == "failed" else None


def _fetches_for(job: state.Training, task: tasks.Task) -> bool:
    if task.kind == "training_trainer":
        return task.facts["name"] in (job.recipe["trainer"], "describer")
    return task.kind == "download" and job.recipe["bundle"] in task.facts.get("models", ())


def _picture(call: Call, job: state.Training, picture: state.Picture) -> dict[str, Any]:
    """What a person writes is taken as it is. When it would teach something else than they think, the page says so."""
    faults = words.faults(picture.words, job.recipe["words"]["form"], job.aim, job.trigger) if picture.words and picture.written_by == "person" else []
    return {
        "number": picture.number, "file": picture.file, "width": picture.width, "height": picture.height, "kept": picture.kept, "words": picture.words, "means": picture.means, "wish": picture.wish,
        "by": picture.written_by, "notes": [call.say(f"training.words.{code}", words=meant) for code, meant in faults],
    }


def _findings(place: Path, job: state.Training) -> tuple:
    traits = place / "traits.json"
    return _looked_over(place, traits.stat().st_mtime_ns, len(job.pictures)) if traits.is_file() else ()


@lru_cache(maxsize=8)
def _looked_over(place: Path, changed: int, count: int) -> tuple:
    return tuple(checking.findings(place, state.load(place)))


def _run(call: Call, job: state.Training) -> dict[str, Any] | None:
    run = job.run
    if run is None or run.why == "new":
        return None
    left = (run.total - run.step) * run.seconds_per_step if run.state == "training" else 0
    return {
        "state": run.state, "why": run.why, "step": run.step, "total": run.total, "save_every": run.save_every, "say": running.sentence(call, run), "seconds_left": round(left),
        "samples": [{"step": s.step, "file": Path(s.file).name} for s in run.samples], "versions": [{"id": v.id, "step": v.step} for v in run.versions],
        "seconds_per_step": run.seconds_per_step, "loss": run.loss, "resolution": job.recipe["cards"][str(run.card_gb)]["resolution"], "card": run.card, "trouble": run.trouble if run.state == "failed" else None,
    }


def _before(call: Call, job: state.Training) -> dict[str, Any]:
    """What it takes, said before anything starts, and what has to be fetched first."""
    recipe, needs = Recipe(**job.recipe), []
    size = job.run.card_gb if job.run else _card_size(recipe)
    if not size:
        return {"needs": [], "say": "", "trouble": Trouble("training_card_too_small", base=recipe.base, needs=recipe.smallest_card, has=round(memory.total / 1024) if (memory := card.memory()) else 0).told(call.language)}
    steps, _ = recipe.steps(len(job.kept_pictures))
    if card.practising():
        return {"needs": [], "trouble": None, "say": call.say("training.page.before.rehearsal", minutes=max(1, round(steps * float(os.environ.get("UNDERLIGHT_PRACTICE_PACE", "0.02")) / 60)))}
    if not trainers.is_installed(call, recipe.trainer):
        needs.append({"do": "get_trainer", "with": {"name": recipe.trainer}, "bytes": trainers.download_bytes(call, trainers.wanted(recipe.trainer))})
    if recipe.bundle and (absent := missing(call, recipe.bundle)):
        needs.append({"do": "get_ready", "with": {"model": recipe.bundle}, "bytes": sum(file["bytes"] for file in absent)})
    seconds, own = running.seconds_per_step(call, recipe, size)
    minutes = max(1, round(steps * seconds / 60))
    how = "own" if own else "like" if seconds else "unknown"
    return {"needs": needs, "trouble": None, "say": call.say(f"training.page.before.{how}", minutes=minutes, card=running.card_name() or "GPU", disk=round(running.ROOM / 1e9))}


def _comparison(call: Call, job: state.Training, place: Path, which: str) -> dict[str, Any] | None:
    sheet: state.Comparison | None = getattr(job, which)
    if sheet is None:
        return None
    from .comparison_sheet import head, label

    told: dict[str, Any] = {
        "columns": [{"id": column["id"], "version": column["version"], "is": comparing.version_name(call, column["id"]) if which == "comparison" and column["version"] else head(call, job, column, which)} for column in sheet.columns],
        "rows": [{"id": row["id"], "is": label(call, row), "answer": sheet.answers.get(row["id"]), "cells": {c["id"]: sheet.cells.get(f"{row['id']}/{c['id']}") for c in sheet.columns}} for row in sheet.rows],
        "drawn": len(sheet.cells), "whole": len(sheet.columns) * len(sheet.rows), "verdict": None, "notes": [],
    }
    if not sheet.missing and which == "comparison":
        told["notes"] = _notes(call, place, sheet)
    if sheet.answered:
        verdict = comparing.judged(call, job, place, which, sheet).result
        told["verdict"] = {**verdict, "say": _snug(verdict["say"])}
    return told


def _snug(text: str) -> str:
    """Chinese and Japanese set no space between "第 3 版" and the word after it, only where an id like "v3" would stand."""
    return re.sub(r"(?<=[\u4e00-\u9fff]) (?=[\u3040-\u30ff\u4e00-\u9fff])", "", text)


_noted: dict[tuple, list[str]] = {}


def _notes(call: Call, place: Path, sheet: state.Comparison) -> list[str]:
    from .comparison_sheet import notes

    key = (place, call.language, sheet.answered, *map(str, sheet.answers.values()), *sheet.cells.values())
    if key not in _noted:
        _noted[key] = [_snug(note) for note in notes(call, place, sheet)]
    return _noted[key]
