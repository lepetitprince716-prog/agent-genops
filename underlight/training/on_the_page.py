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
from . import card, checking, choosing, comparing, describing, running, state, trainers, ways, words
from .files import link
from .recipes import Recipe, choose, recipes
from .trainers import about, old_settings
from .values import WORDS, Word, with_changes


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
    base: Annotated[str, "Another model to train for: anima, illustrious, krea2 or moss. Leave empty to stay with the same."] = "",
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
    like: Annotated[str, "Full path of a settings file from an earlier training (.toml, .json, .yaml). Its values are taken over, and what has no counterpart here is listed."] = "",
) -> Answer:
    """Every setting of a training with its reason, beside the values of the recipe as it is shipped, and change some of them."""
    job = state.read(call, training)
    if (change or like) and job.run:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    recipe, trainer = Recipe(**job.recipe), ways.first(call, job)
    size = ways.card_size(job) or recipe.smallest_card
    shipped = recipe.shipped(size, trainer.name)
    old = old_settings.read(choosing.file_at(like), about.everyone(state.home(call)), job.a_look) if like else None
    if old:
        change = {**old.taken, **change}
    if change:
        mine = with_changes(shipped, job.values, {_KNOWN_AS.get(name, name): value for name, value in change.items()})
        job = state.change(state.folder(call, job.id), lambda now: replace(now, values=mine))
    now = ways.values_of(job, trainer.name, size)
    rows = [_row(call, name, now[name], shipped.get(name), trainer, job.run is None) for name in WORDS if name in now]
    steps, apart = recipe.steps(job.a_look, now)
    more = {name: {**_allowed(word), "why": call.say(f"training.why.{name}")} for name, word in WORDS.items() if name not in now}
    came = {"like": {"written_for": old.trainer, "taken": old.taken, "not_taken": old.refused, "no_counterpart": sorted(old.strange)[:60]}} if old else {}
    return Answer({**came, "training": job.id, "rows": rows, "steps": steps, "save_every": apart, "pictures": len(job.kept_pictures), "from": call.say(f"training.from.{recipe.id}"), "can_change": job.run is None, "more": more})


# Words other trainers use for some of ours.
_KNOWN_AS = {"epochs": "looks", "save_every_n_epochs": "save_after_looks", "batch_size": "batch", "together": "batch", "network_dim": "rank", "network_alpha": "alpha", "optimizer_type": "optimizer", "lr_scheduler": "scheduler", "gradient_accumulation_steps": "gather"}


def _row(call: Call, name: str, value: Any, shipped: Any, trainer: about.About, open_: bool) -> dict[str, Any]:
    allowed = {} if not open_ else _allowed(WORDS[name])
    return {"name": name, "is": _name_of(name, trainer), "value": value, "shipped": shipped, "why": call.say(f"training.why.{name}"), "ruler": WORDS[name].ruler, **allowed}


def _allowed(word: Word) -> dict[str, Any]:
    return {"least": word.least, "most": word.most, "step": word.step if word.kind == "whole" else 0} if word.kind in ("whole", "number") else {"choices": list(word.choices)} if word.kind == "choice" else {"kind": word.kind}


def _name_of(name: str, trainer: about.About) -> str:
    """As this trainer calls it, because that is what people look up."""
    rule = trainer.words.get(name)
    target = rule if isinstance(rule, str) else rule.get("to") if isinstance(rule, dict) else None
    return name if not isinstance(target, str) or target.endswith("[]") else target.split(":")[-1].split(".")[-1].lstrip("-")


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
        return task.facts["name"] == "describer" or job.recipe["base"] in getattr(about.everyone().get(task.facts["name"]), "bases", {})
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
        "state": run.state, "why": run.why, "step": run.step, "total": run.total, "save_every": run.save_every, "say": _snug(running.sentence(call, run)), "seconds_left": round(left),
        "samples": [{"step": s.step, "file": Path(s.file).name} for s in run.samples], "versions": [{"id": v.id, "step": v.step} for v in run.versions],
        "seconds_per_step": run.seconds_per_step, "loss": run.loss, "resolution": ways.values_of(job, "").get("resolution"), "card": run.card, "trouble": run.trouble if run.state == "failed" else None,
    }


def _before(call: Call, job: state.Training) -> dict[str, Any]:
    """What it takes, said before anything starts, and what has to be fetched first."""
    recipe, needs = Recipe(**job.recipe), []
    size = ways.card_size(job)
    if not size:
        return {"needs": [], "say": "", "trouble": Trouble("training_card_too_small", base=recipe.base, needs=recipe.smallest_card, has=round(memory.total / 1024) if (memory := card.memory()) else 0).told(call.language)}
    try:
        way = ways.chosen(call, job)
    except Trouble as trouble:
        return {"needs": [], "say": "", "trouble": trouble.told(call.language)}
    steps, _ = recipe.steps(job.a_look, ways.values_of(job, way.about.name, size))
    pace = float(os.environ.get("UNDERLIGHT_PRACTICE_PACE", "0.02")) if card.practising() else way.seconds
    who = {"trainer": way.about.name, "name": way.name, "folder": way.folder, "minutes": max(1, round(steps * pace / 60)) if pace else None}
    if card.practising():
        return {"needs": [], "trouble": None, "who": who, "say": call.say("training.page.before.rehearsal")}
    if way.copy is None:
        needs.append({"do": "get_trainer", "with": {"name": way.about.name}, "bytes": way.bytes})
    if (bundle := running.bundle_of(job, way)) and (absent := missing(call, bundle)):
        needs.append({"do": "get_ready", "with": {"model": bundle}, "bytes": sum(file["bytes"] for file in absent)})
    if (folder := ways.folder_of(job, way)) and not trainers.is_installed(call, folder):
        needs.append({"do": "get_trainer", "with": {"name": folder}, "bytes": trainers.download_bytes(call, trainers.wanted(folder))})
    how = "unknown" if not way.seconds else "own" if way.tested == "here" else "like"
    return {"needs": needs, "trouble": None, "who": who, "say": call.say(f"training.page.before.{how}", card=ways.card_name() or "GPU", disk=round(running.ROOM / 1e9))}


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
    return re.sub(r"(?<=[\u4e00-\u9fff。]) (?=[\u3040-\u30ff\u4e00-\u9fff])", "", text)


_noted: dict[tuple, list[str]] = {}


def _notes(call: Call, place: Path, sheet: state.Comparison) -> list[str]:
    from .comparison_sheet import notes

    key = (place, call.language, sheet.answered, *map(str, sheet.answers.values()), *sheet.cells.values())
    if key not in _noted:
        _noted[key] = [_snug(note) for note in notes(call, place, sheet)]
    return _noted[key]
