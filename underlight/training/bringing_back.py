"""Finished files of any trainer, taken into Compare and Keep."""
from __future__ import annotations

import hashlib
import os
import re
import struct
from dataclasses import replace
from itertools import islice
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation
from . import layers, state
from .files import read_json
from .keeping import write_clean
from .recipes import Recipe, recipes
from .taking_out import NOTE
from .trainers import about

_AT_MOST = 40
_FOLDERS = 500
_NAMELESS = ("adapter_model", "pytorch_lora_weights")
_ASIDE = re.compile(r"state|cache|prepared", re.I)


@operation(writes=True, offline=True)
def train_bring_back(
    call: Call,
    files: Annotated[list[str], "Full paths of finished .safetensors files, or of the folder they lie in."],
    training: Annotated[str, "Which training they belong to. Leave empty for a folder that train_take_out made, it says so itself, and for files that belong to no training here: they get one of their own."] = "",
    base: Annotated[str, "The model they were trained for, only when the answer says that it cannot be read from the file."] = "",
    name: Annotated[str, "What the style is called, for files with a training of their own."] = "",
    trigger: Annotated[str, "The word that calls the style, if it was trained with one, for files with a training of their own."] = "",
    aim: Annotated[state.Aim, "style: how things are drawn. character: who is drawn. For files with a training of their own."] = "style",
) -> Answer:
    """Take in files that were trained elsewhere, with any trainer: they become versions, are compared like any other, and the best one is kept. The base is read from the names of the layers, nothing in a file is run, and what does not fit is said at once. The person's own files stay as they are."""
    paths, deeper = _paths(files)
    note = _note(paths)
    training = training or _belongs(call, note)
    job = state.read(call, training) if training else None
    if job and job.stage in ("check", "describe"):
        raise Trouble("training_not_ready", Repair({"check": "train_check", "describe": "train_words"}[job.stage], {"training": job.id}), name=job.name)
    if job and job.run and job.run.why != "brought" and (job.run.versions or job.run.state in ("starting", "training", "waiting")):
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    wanted = job.recipe["base"] if job else base
    good, refused = [], []
    for path in paths:
        try:
            found = layers.read(path)
            if not found.base and not base:
                raise layers.Unfit("unknown_base")
            its = found.base or base
            if wanted and its != wanted:
                refused.append(_refusal(path, "other_base", its=layers.name_of(its), wanted=layers.name_of(wanted)))
                continue
            if all(recipe.base != its for recipe in recipes().values()):
                refused.append(_refusal(path, "no_way", its=layers.name_of(its)))
                continue
            wanted = its
            good.append((path, found))
        except layers.Unfit as why:
            refused.append(_refusal(path, str(why)))
        except OSError as error:
            refused.append(_refusal(path, "unreadable", detail=str(error)[:120]))
    if not good:
        raise Trouble("training_nothing_to_bring", file=refused[0]["file"], why=refused[0]["why"], count=len(refused))
    if own := job is None:
        name, trigger = name or str(note.get("name", "")), trigger or str(note.get("trigger", ""))
        recipe = _recipe(wanted, aim)
        job = state.new(call, name or good[0][0].stem, recipe.aim, recipe.told(), trigger.strip())
    job, same = _taken(state.folder(call, job.id), job, good)
    first = good[0][1]
    trainers = about.everyone(state.home(call))
    by = next((name for name in (note.get("trainer"), first.trainer) if name in trainers), "")
    told: dict[str, Any] = {
        "training": job.id, "name": job.name, "base": layers.name_of(wanted), "network": first.network, "rank": first.rank or None, "layers": first.count, **({"trained_with": by} if by else {}),
        "versions": [{"version": version.id, "file": version.name, "step": version.step or None, **({"epoch": version.epoch} if version.epoch and not version.step else {})} for version in job.run.versions], "same_as_another": same,
        "not_taken": [{"file": one["file"], "why": call.say(one["why"]["text"], **{key: value for key, value in one["why"].items() if key != "text"})} for one in refused],
        "say": call.say("training.back.done", count=len(job.run.versions), base=call.say(f"training.base.{wanted}")), **state.page(call, job.id),
    }
    waiting = [f"{other.name} ({other.id})" for other in state.recent(call) if other.id != job.id and other.recipe["base"] == wanted and other.pictures and other.run is None][:5] if own else []
    notes = (("own", own and not trigger), ("whose", waiting), ("deeper", deeper), ("reader", first.reader), ("family", wanted == "illustrious"), ("four", len(job.run.versions) > 4))
    if said := [call.say(f"training.back.note.{name}", names=", ".join(true) if isinstance(true, list) else "") for name, true in notes if true]:
        told["notes"] = said
    return Answer(told, Next("train_compare", {"training": job.id}, call.say("training.next.compare_brought")))


def _paths(given: list[str]) -> tuple[list[Path], list[str]]:
    """The files, and the folders below a named one that hold more of them and were not opened."""
    found: list[Path] = []
    deeper: dict[Path, str] = {}
    for one in given:
        path = Path(one.strip().strip('"'))
        if not path.is_absolute() or not path.exists():
            raise Trouble("training_no_such_file", given=one)
        here, below = _in(path) if path.is_dir() else ([path], [])
        found += here
        deeper |= {path / name: name for name in below}
    if not found:
        raise Trouble("training_no_files_there", given=", ".join(given)[:200])
    if len(found) > _AT_MOST:
        raise Trouble("training_too_many_files", count=len(found), most=_AT_MOST)
    return list(dict.fromkeys(found)), [name for folder, name in deeper.items() if not set(folder.glob("*.safetensors")) <= set(found)]


def _in(folder: Path) -> tuple[list[Path], list[str]]:
    """Some trainers give every version a folder of its own. Prepared pictures and kept states are passed over."""
    if here := sorted(folder.glob("*.safetensors")):
        below = (Path(at).relative_to(folder).as_posix() for at, _, names in islice(os.walk(folder), 1, _FOLDERS) if any(name.endswith(".safetensors") for name in names))
        return here, sorted(name for name in below if not _ASIDE.search(name))
    return sorted(file for file in folder.glob("**/*.safetensors") if not _ASIDE.search(file.relative_to(folder).parent.as_posix())), []


def _note(paths: list[Path]) -> dict[str, Any]:
    """What train_take_out wrote into the folder they lie in."""
    notes = (read_json(folder / NOTE) for folder in dict.fromkeys(folder for path in paths for folder in path.parents[:4]))
    return next((note for note in notes if isinstance(note, dict) and isinstance(note.get("training"), str)), {})


def _belongs(call: Call, note: dict[str, Any]) -> str:
    """That training, if it is still here."""
    told = note.get("training", "")
    return told if told.isalnum() and (state.folder(call, told) / "job.json").is_file() else ""


def _refusal(path: Path, why: str, **facts: Any) -> dict[str, Any]:
    return {"file": path.name, "why": {"text": f"training.back.{why}", **facts}}


def _recipe(base: str, aim: str) -> Recipe:
    return min((recipe for recipe in recipes().values() if recipe.base == base), key=lambda recipe: recipe.aim != aim)


def _taken(place: Path, job: state.Training, good: list[tuple[Path, layers.Layers]]) -> tuple[state.Training, list[str]]:
    """Copies under names ComfyUI finds, without what the trainer noted about the person's pictures. In the order of their steps, a file that does not tell its own last."""
    before = job.run.versions if job.run else ()
    seen, same, fresh = {_weights(place / version.file) for version in before}, [], []
    for path, found in sorted(good, key=lambda one: (*_turn(one[1]), one[0].name)):
        if (proof := _weights(path, *found.alphas.values())) in seen:
            same.append(path.name)
            continue
        seen.add(proof)
        file = f"run/brought/{len(before) + len(fresh) + 1}.safetensors"
        (place / file).parent.mkdir(parents=True, exist_ok=True)
        write_clean(path, place / file, {}, found.names, found.alphas)
        fresh.append(state.Version("", found.step, file, f"{path.parent.name}/{path.name}" if path.stem in _NAMELESS else path.name, found.epoch))
    ordered = sorted((*before, *fresh), key=_turn)
    versions = tuple(replace(version, id=f"v{number}") for number, version in enumerate(ordered, 1))
    last = max(version.step for version in versions)
    run = replace(job.run or state.Run(last, last, 0), total=last, save_every=last, step=last, state="done", why="brought", trouble=None, versions=versions)
    if not fresh:
        return job, same
    return state.change(place, lambda now: replace(now, looked_over=True, run=run, comparison=None, strengths=None, chosen="")), same


def _turn(one: layers.Layers | state.Version) -> tuple[int, int]:
    return one.step or 1 << 60, one.epoch or 1 << 60


def _weights(path: Path, *alphas: float) -> str:
    told, _ = layers.header(path)
    proof = hashlib.sha256()
    with open(path, "rb") as file:
        file.seek(-max(layer["data_offsets"][1] for layer in told.values()), 2)
        while piece := file.read(1 << 22):
            proof.update(piece)
    proof.update(b"".join(struct.pack("<f", alpha) for alpha in alphas))
    return proof.hexdigest()
