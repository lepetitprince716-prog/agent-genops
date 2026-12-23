"""Who trains, and with which values, before the first step."""
from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, Repair, Trouble, operation
from . import choosing, running, state, ways
from .recipes import Recipe, look
from .trainers import about, old_settings, whole_looks
from .trainers.about import About
from .values import WORDS, Word, with_changes

_LISTED = 60


@operation(writes=True, offline=True)
def train_recipe(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    change: Annotated[dict[str, Any], 'New values by name, for example {"looks": 20}. null gives one back to the recipe. Only before something was learnt.'] = {},
    trainer: Annotated[str, "Who is to train, as train_ways names it under `trainer`. auto: the best one, as without a choice."] = "",
    folder: Annotated[str, "Where the person's own copy of a trainer lies. Leave empty for the one fetched by us."] = "",
    like: Annotated[str, "Full path of a settings file from an earlier training (.toml, .json, .yaml). Its values are taken over; the answer says under `like` what became of each, what was changed, and what has no counterpart. Tell the person what differs."] = "",
) -> Answer:
    """Every setting of a training with its reason, beside the values of the recipe as it is shipped, and change some of them or the trainer. Nothing here has to be touched: change one thing at a time, and only for a reason."""
    job = state.read(call, training)
    may_change = job.run is None or job.run.state == "failed" and not job.run.versions and not job.run.resume
    if (change or trainer or folder or like) and not may_change:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    if trainer or folder:
        job = _changed(call, job, hands=_hands(call, job, trainer, folder))
    way, recipe = ways.first(call, job), Recipe(**job.recipe)
    who = way.about
    size = ways.card_size(job) or recipe.smallest_card
    shipped = recipe.shipped(size, who.name)
    old = old_settings.read(choosing.file_at(like), about.everyone(state.home(call)), job.a_look, job.repeats, shipped.get("batch", 1)) if like else None
    # What a trainer is not told, it does not do. Only the recipe would.
    off = {name: WORDS[name].plain for name, value in shipped.items() if WORDS[name].plain not in (None, value) and name not in {*old.taken, *old.refused, *old.unknown}} if old else {}
    if old:
        change = {**off, **old.taken, **change}
    if change:
        job = _changed(call, job, values=with_changes(shipped, job.values, {_ours(name, who): value for name, value in change.items()}))
        # Where nobody chose, other values may bring another trainer to the front.
        way = ways.first(call, job)
        who, shipped = way.about, recipe.shipped(size, way.about.name)
    now = ways.values_of(job, who.name, size)
    steps, apart = recipe.steps(job.a_look, now)
    came = {"like": _came(old, off, [name for name in now if name not in {*change, *old.refused, *job.values}])} if old else {}
    return Answer({
        **came,
        "training": job.id, "trainer": who.name, "folder": (job.hands or {}).get("folder", ""), "chosen": job.hands is not None,
        "goes_without": ways.goes_without(call, job, way),
        "rows": [_row(call, name, now[name], shipped.get(name), who, may_change, ways.goes_without(call, job, way, name) if name in way.left_out else "") for name in WORDS if name in now], "steps": steps, "save_every": apart, "sum": _sum(call, job, recipe, who, now), "pictures": len(job.kept_pictures), "from": call.say(f"training.from.{recipe.id}"), "can_change": may_change,
        "more": {name: {**_allowed(word), "why": call.say(f"training.why.{name}")} for name, word in WORDS.items() if name not in now},
    })


def _came(old: old_settings.Read, off: dict[str, Any], recipes: list[str]) -> dict[str, Any]:
    """What became of an old file. What was changed or left out is said in every case, the rest only where there is something."""
    strange, more = sorted(old.strange), len(old.strange) - _LISTED
    known = {"steps_then": old.steps, "changed": old.changed, "off": sorted(off), "did_not_count": old.idle, "not_there": old.not_there, "from_the_recipe": recipes}
    return {"written_for": old.trainer, "taken": old.taken, "not_taken": old.refused, "no_counterpart": strange[:_LISTED] + ([f"+{more}"] if more > 0 else []), **{name: value for name, value in known.items() if value}}


def _changed(call: Call, job: state.Training, **known: Any) -> state.Training:
    """What was tried or went wrong before counts for the old values only."""
    place = state.folder(call, job.id)
    (place / state.TRY / "failed.json").unlink(missing_ok=True)
    return state.change(place, lambda now: replace(now, run=None, tried=None, **known))


def _hands(call: Call, job: state.Training, trainer: str, folder: str) -> dict[str, str] | None:
    if folder:
        found = [copy for copy in ways.name_folder(call, folder) if trainer in ("", "auto", copy.about.name)]
        if not found:
            raise Trouble("training_no_trainer_there", Repair("train_ways", {"training": job.id}), given=folder)
        hands = {"trainer": found[0].about.name, "folder": str(found[0].folder)}
    elif trainer == "auto":
        return None
    else:
        ways.known(call, trainer)
        hands = {"trainer": trainer, "folder": ""}
    ways.chosen(call, replace(job, hands=hands))
    return {**hands, "by": "person" if call.door == "page" else "ai"}


def _sum(call: Call, job: state.Training, recipe: Recipe, trainer: About, now: dict[str, Any]) -> str:
    """What the trainer will really do, which is not always what the values ask for: the last version has to be the finished one."""
    steps, save_every = recipe.steps(job.a_look, now)
    a_look = look(job.a_look, now)
    whole = whole_looks(trainer, steps, save_every, a_look)
    looks, apart = whole or (round(steps / a_look, 1), round(save_every / a_look, 1))
    said = call.say("training.sum.looks" if whole else "training.sum", pictures=len(job.kept_pictures), looks=f"{looks:g}", apart=f"{apart:g}", steps=steps, save_every=save_every)
    if now["looks"] * a_look > recipe.most_steps:
        said += call.say("training.sum.most", most=recipe.most_steps)
    elif abs(apart - now["save_after_looks"]) >= 0.05:
        said += call.say("training.sum.rounded")
    return said


# Words other trainers use for some of ours.
_KNOWN_AS = {"epochs": "looks", "save_every_n_epochs": "save_after_looks", "batch_size": "batch", "together": "batch", "network_dim": "rank", "network_alpha": "alpha", "max_train_epochs": "looks", "train_batch_size": "batch", "optimizer_type": "optimizer", "lr_scheduler": "scheduler", "gradient_accumulation_steps": "gather"}


def _row(call: Call, name: str, value: Any, shipped: Any, trainer: About, may_change: bool, without: str) -> dict[str, Any]:
    allowed = {} if not may_change else _allowed(WORDS[name])
    called = _name_of(name, trainer)
    return {"name": name, "is": called or name, "called": called, "value": value, "shipped": shipped, "why": f"{without} {call.say(f'training.why.{name}')}".strip(), "ruler": WORDS[name].ruler, **allowed}


def _allowed(word: Word) -> dict[str, Any]:
    return {"least": word.least, "most": word.most, "step": word.step if word.kind == "whole" else 0} if word.kind in ("whole", "number") else {"choices": list(word.choices)} if word.kind == "choice" else {"kind": word.kind}


def _ours(name: str, trainer: About) -> str:
    """Our word for what somebody calls it in the words of the trainer. The gap between versions counts in steps in some, so that one is only taken by the names above."""
    return name if name in WORDS else _KNOWN_AS.get(name) or next((word for word in WORDS if word != "save_after_looks" and _name_of(word, trainer) == name), name)


def _name_of(name: str, trainer: About) -> str:
    """As this trainer calls it, because that is what people look up. Empty when it has no word for it."""
    rule = trainer.words.get(name)
    target = rule if isinstance(rule, str) else rule.get("to") if isinstance(rule, dict) else None
    if isinstance(target, str):
        return "" if target.endswith("[]") else _last(target)
    if found := _holds(trainer.writes, f"{{{name}}}"):
        return _last(found)
    in_steps = {_last(_holds(trainer.writes, hole)) for hole in ("{steps}", "{save_every}")}
    if also := [word for word in trainer.also.get(name, []) if word not in in_steps]:
        return also[0]
    return _last(_holds(trainer.writes, "{save_every}")) if name == "save_after_looks" else ""


def _last(target: str) -> str:
    return target.split(":")[-1].split(".")[-1].lstrip("-")


def _holds(told: Any, hole: str, under: str = "") -> str:
    """The name under which a trainer's files carry this value."""
    if isinstance(told, dict):
        return next((found for name, one in told.items() if (found := _holds(one, hole, name))), "")
    if isinstance(told, list):
        return next((found for one in told if (found := _holds(one, hole, under))), "")
    return under if told == hole else ""
