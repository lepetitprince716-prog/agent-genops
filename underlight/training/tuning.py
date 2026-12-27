"""Who trains, and with which values, before the first step."""
from __future__ import annotations

import json
import math
from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, Repair, Trouble, operation
from . import allowing, choosing, running, state, ways
from .recipes import Recipe, look
from .trainers import about, old_settings, whole_looks
from .trainers.about import About
from .values import WORDS, Word, together, with_changes

_LISTED = 60


@operation(writes=True, offline=True)
def train_recipe(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    change: Annotated[dict[str, Any], 'New values by name, for example {"looks": 20}. Who thinks in steps names `steps`, and `save_every` for the steps between two versions. null gives one back to the recipe. Only before something was learnt.'] = {},
    trainer: Annotated[str, "Who is to train, as train_ways names it under `trainer`. auto: the best one, as without a choice."] = "",
    folder: Annotated[str, "Where the person's own copy of a trainer lies. Leave empty for the one fetched by us."] = "",
    like: Annotated[str, "Full path of a settings file from an earlier training (.toml, .json, .yaml). Its values are taken over; the answer says under `like` what became of each, what was changed, and what has no counterpart. Tell the person what differs."] = "",
) -> Answer:
    """Every setting of a training with its reason, beside the values of the recipe as it is shipped, and change some of them or the trainer. Nothing here has to be touched: change one thing at a time, and only for a reason."""
    job = state.read(call, training)
    may_change = job.run is None or job.run.state == "failed" and not job.run.learnt
    if (change or trainer or folder or like) and not may_change:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    if trainer or folder:
        job = _changed(call, job, hands=_hands(call, job, trainer, folder))
    way, recipe = ways.first(call, job), Recipe(**job.recipe)
    who = way.about
    size = ways.card_size(job) or recipe.smallest_card
    shipped = recipe.shipped(size, who.name)
    old = old_settings.read(choosing.file_at(like), about.everyone(state.home(call)), job.a_look, job.repeats, shipped.get("batch", 1)) if like else None
    if old:
        lost = {name: value for name, value in old.taken.items() if value != WORDS[name].plain and not _takes(name, who, recipe.base)}
        old = replace(old, taken={name: value for name, value in old.taken.items() if name not in lost}, strange={**old.strange, **{_name_of(name, who, "") or name: value for name, value in lost.items()}})
    # What a trainer is not told, it does not do. Only the recipe would.
    off = {name: WORDS[name].plain for name, value in shipped.items() if WORDS[name].plain not in (None, value) and name not in {*old.taken, *old.refused, *old.unknown}} if old else {}
    if old:
        # Without a gap of its own in the file the versions are laid so that its length stays exact.
        exact = {"steps": old.steps} if "looks" in old.taken and "save_after_looks" not in old.taken and 0 < old.steps <= recipe.most_steps else {}
        change = {**off, **old.taken, **exact, **change}
    if change:
        named = {_ours(name, who, recipe.base): value for name, value in change.items()}
        job = _changed(call, job, values=with_changes(shipped, job.values, _in_looks(named, job, recipe, shipped)), turned=_turned(call, job, (named.keys() - off.keys()) | ({"steps"} if old and "looks" in old.taken else set()), named))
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
        "rows": _with_steps(call, job, recipe, who, now, shipped, may_change, [_row(call, job, name, now[name], shipped.get(name), who, may_change, ways.goes_without(call, job, way, name) if name in way.left_out else "") for name in WORDS if name in now]), "steps": steps, "save_every": apart, "sum": _sum(call, job, recipe, who, now), "sum_around_steps": _sum(call, job, recipe, who, now, "\n").split("\n"), "pictures": len(job.kept_pictures), "from": call.say(f"training.from.{recipe.id}"), "can_change": may_change,
        "more": {name: {**_allowed(word, who, recipe.base), "why": call.say(f"training.why.{name}")} for name, word in WORDS.items() if name not in now and _takes(name, who, recipe.base)},
        "not_here": [name for name in WORDS if name not in now and not _takes(name, who, recipe.base)],
    })


def _came(old: old_settings.Read, off: dict[str, Any], recipes: list[str]) -> dict[str, Any]:
    """What became of an old file. What was changed or left out is said in every case, the rest only where there is something."""
    strange, more = sorted(old.strange), len(old.strange) - _LISTED
    known = {"steps_then": old.steps, "changed": old.changed, "off": sorted(off), "did_not_count": old.idle, "not_there": old.not_there, "from_the_recipe": recipes}
    return {"written_for": old.trainer, "taken": old.taken, "not_taken": old.refused, "no_counterpart": strange[:_LISTED] + ([f"+{more}"] if more > 0 else []), **{name: value for name, value in known.items() if value}}


def _in_looks(named: dict[str, Any], job: state.Training, recipe: Recipe, shipped: dict[str, Any]) -> dict[str, Any]:
    """Many count in steps. We count in looks, so that a value still means the same with more pictures."""
    if not named.keys() & {"steps", "save_every"}:
        return named
    rest = {name: value for name, value in named.items() if name not in ("steps", "save_every")}
    steps, save_every = named.get("steps", 0), named.get("save_every", 0)
    given_back = {**({"looks": None, "save_after_looks": None} if steps is None else {}), **({"save_after_looks": None} if save_every is None else {})}
    now = together(shipped, {name: value for name, value in {**job.values, **rest, **given_back}.items() if value is not None})
    if not steps and not save_every:
        return {**rest, **given_back}
    return {**rest, **given_back, **recipe.in_looks(steps or recipe.steps(job.a_look, now)[0], job.a_look, now, save_every or 0)}


def _turned(call: Call, job: state.Training, names: set[str], named: dict[str, Any]) -> tuple[str, ...]:
    """Yellow on the page. What an AI sets is its own again, and of looks and steps the one that was touched last counts."""
    before = set(job.turned) - names - ({"looks", "steps"} if names & {"looks", "steps"} else set())
    return tuple(sorted(before | ({name for name in names if named.get(name, "") is not None} if call.door == "page" else set())))


def _changed(call: Call, job: state.Training, **known: Any) -> state.Training:
    """What was tried or went wrong before counts for the old values only."""
    place = state.folder(call, job.id)
    (place / state.TRY / "failed.json").unlink(missing_ok=True)
    return state.change(place, lambda now: replace(now, run=None, tried=None, **known))


def _hands(call: Call, job: state.Training, trainer: str, folder: str) -> dict[str, str] | None:
    if folder:
        name = "" if trainer in ("", "auto") else ways.known(call, trainer).name
        found = [copy for copy in ways.name_folder(call, folder) if name in ("", copy.about.name)]
        if not found:
            raise Trouble("training_no_trainer_there", Repair("train_ways", {"training": job.id}), given=folder)
        hands = {"trainer": found[0].about.name, "folder": str(found[0].folder)}
    elif trainer == "auto":
        return None
    else:
        name = ways.known(call, trainer).name
        lie = [way.folder for way in ways.everyone(call, job) if way.about.name == name]
        hands = {"trainer": name, "folder": lie[0] if lie and "" not in lie else ""}
    taken = ways.chosen(call, replace(job, hands=hands))
    if call.door == "page" and taken.folder:
        allowing.keep(call, allowing.facts(taken.copy, job.recipe["base"]))
    return {**hands, "by": "person" if call.door == "page" else "ai"}


def _sum(call: Call, job: state.Training, recipe: Recipe, trainer: About, now: dict[str, Any], there: str = "") -> str:
    """What the trainer will really do, which is not always what the values ask for: the last version has to be the finished one. `there` stands for the number of steps where somebody can write it."""
    steps, save_every = recipe.steps(job.a_look, now)
    a_look = look(job.a_look, now)
    whole = whole_looks(trainer, steps, save_every, a_look)
    looks, apart = whole or (round(steps / a_look, 1), round(save_every / a_look, 1))
    said = call.say("training.sum.looks" if whole else "training.sum", pictures=len(job.kept_pictures), looks=f"{looks:g}", apart=f"{apart:g}", steps=there or steps, save_every=save_every)
    if now["looks"] * a_look > recipe.most_steps:
        said += call.say("training.sum.most", most=recipe.most_steps)
    elif abs(apart - now["save_after_looks"]) >= 0.05:
        said += call.say("training.sum.rounded")
    return said


# Words other trainers use for some of ours.
_KNOWN_AS = {"epochs": "looks", "save_every_n_epochs": "save_after_looks", "batch_size": "batch", "together": "batch", "network_dim": "rank", "network_alpha": "alpha", "max_train_epochs": "looks", "train_batch_size": "batch", "optimizer_type": "optimizer", "lr_scheduler": "scheduler", "gradient_accumulation_steps": "gather"}


def _row(call: Call, job: state.Training, name: str, value: Any, shipped: Any, trainer: About, may_change: bool, without: str = "") -> dict[str, Any]:
    base = job.recipe["base"]
    allowed = {} if not may_change else _allowed(WORDS[name], trainer, base)
    called = _name_of(name, trainer, base)
    return {"name": name, "is": called or name, "called": called, "value": round(value, 2) if name in ("looks", "save_after_looks") else value, "shipped": shipped, "changed": name in job.values, "yours": name in job.values and name in job.turned, "why": f"{without} {call.say(f'training.why.{name}')}".strip(), "ruler": WORDS[name].ruler, **allowed}


def _with_steps(call: Call, job: state.Training, recipe: Recipe, trainer: About, now: dict[str, Any], shipped: dict[str, Any], may_change: bool, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Beside the looks the steps they come to, for whoever counts in steps. A trainer that only knows whole looks could not hold them."""
    steps, save_every = recipe.steps(job.a_look, now)
    each = look(job.a_look, now)
    if whole_looks(trainer, steps, save_every, each):
        return rows
    called = _name_of("steps", trainer, recipe.base)
    as_shipped, _ = recipe.steps(job.a_look, {**now, **{name: shipped[name] for name in ("looks", "save_after_looks")}})
    allowed = {"least": math.ceil(WORDS["looks"].least * each), "most": int(min(recipe.most_steps, WORDS["looks"].most * each)), "step": 1} if may_change else {}
    changed = "looks" in job.values
    return [rows[0], {"name": "steps", "is": called or "steps", "called": called, "value": steps, "shipped": as_shipped, "changed": changed, "yours": changed and "steps" in job.turned, "why": call.say("training.why.steps"), "ruler": False, **allowed}, *rows[1:]]


def _allowed(word: Word, trainer: About, base: str) -> dict[str, Any]:
    if word.kind in ("whole", "number"):
        return {"least": word.least, "most": word.most, "step": word.step or int(word.kind == "whole")}
    if word.kind != "choice":
        return {"kind": word.kind}
    names = _rule(word.name, trainer, base)
    known = trainer.bases[base].networks if word.name == "network" and base in trainer.bases else names.get("as") if isinstance(names, dict) else None
    return {"choices": [choice for choice in word.choices if not isinstance(known, (dict, list, tuple)) or choice in known or "*" in known]}


def _takes(name: str, trainer: About, base: str) -> bool:
    """Whether this trainer has a place for the word when it trains this base."""
    keys = trainer.bases[base].keys if base in trainer.bases else {}
    return name in ("looks", "save_after_looks") or _rule(name, trainer, base) is not None or f"{{{name}}}" in json.dumps([trainer.writes, trainer.runs, keys])


def _rule(name: str, trainer: About, base: str) -> Any:
    return {**trainer.words, **(trainer.bases[base].words if base in trainer.bases else {})}.get(name)


def _ours(name: str, trainer: About, base: str) -> str:
    """Our word for what somebody calls it in the words of the trainer. What counts in steps there is taken in steps."""
    return name if name in WORDS else _KNOWN_AS.get(name) or next((word for word in ("steps", "save_every") if name in (word, _in_steps(word, trainer))), "") or next((word for word in WORDS if _name_of(word, trainer, base) == name), name)


def _in_steps(name: str, trainer: About) -> str:
    return _last(_holds(trainer.writes, f"{{{name}}}"))


def _name_of(name: str, trainer: About, base: str) -> str:
    """As this trainer calls it, because that is what people look up. Empty when it has no word for it."""
    rule = _rule(name, trainer, base)
    target = rule if isinstance(rule, str) else rule.get("to") if isinstance(rule, dict) else None
    if isinstance(target, str):
        return "" if target.endswith("[]") else _last(target)
    if found := _holds(trainer.writes, f"{{{name}}}"):
        return _last(found)
    in_steps = {_in_steps(word, trainer) for word in ("steps", "save_every")}
    if also := [word for word in trainer.also.get(name, []) if word not in in_steps]:
        return also[0]
    return _in_steps("save_every", trainer) if name == "save_after_looks" else ""


def _last(target: str) -> str:
    return target.split(":")[-1].split(".")[-1].lstrip("-")


def _holds(told: Any, hole: str, under: str = "") -> str:
    """The name under which a trainer's files carry this value."""
    if isinstance(told, dict):
        return next((found for name, one in told.items() if (found := _holds(one, hole, name))), "")
    if isinstance(told, list):
        return next((found for one in told if (found := _holds(one, hole, under))), "")
    return under if told == hole else ""
