"""Who can do a training on this computer, best first."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Repair, Trouble, operation
from ..machine import computer
from ..models import catalogue, told_size
from . import card, measured, state, trainers, values
from .files import read_json
from .recipes import Recipe
from .recipes import bases
from .recipes import look as one_look
from .trainers import about, copies, handing

_SYSTEM = "windows" if os.name == "nt" else "linux"
EVERYWHERE = "everywhere"
FOLDER = "folder"
"""The role of what a base needs besides the files ComfyUI has."""
Tested = Literal["here", "whole", "short", "read"]


@dataclass(frozen=True)
class Way:
    """One trainer that could do it. `copy` is None when it has to be fetched first, which takes `bytes`. `cannot` says why it is out."""

    about: about.About
    copy: copies.Copy | None
    bytes: int = 0
    seconds: float = 0
    mib: int = 0
    tested: Tested = "read"
    ran_on: int = 0
    """Gigabytes of the smallest graphics card a whole training ran on."""
    left_out: tuple[str, ...] = ()
    cannot: Trouble | None = None

    @property
    def name(self) -> str:
        return self.copy.name if self.copy else f"{self.about.name} {self.about.fetch['version']}" if self.about.fetch else self.about.name

    @property
    def folder(self) -> str:
        return "" if self.copy is None or self.copy.ours or self.copy.practice else str(self.copy.folder)

    @property
    def place(self) -> tuple[int, bool, int, int]:
        """Measured here; tried and here; tried and to be fetched; here and only read; the rest. In each a whole training counts before a short one. Of two that are equal, the one that leaves out fewer of the settings, then the one that needs less."""
        here = self.copy is not None
        rank = 0 if self.tested == "here" and here else 3 if self.tested == "read" and here else 4 if self.tested == "read" else 1 if here else 2
        return rank, self.tested == "short", len(self.left_out), self.mib or 1 << 20


@operation(offline=True, far=False)
def train_ways(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    look: Annotated[str, "A folder with a trainer in it that the person has already, or `everywhere` for the usual places and the programs running now. What is found is remembered."] = "",
) -> Answer:
    """Who can do this training on this computer, best first, with the minutes where somebody measured them, and who cannot and why. Without a choice the first one is taken, so nobody has to ask this."""
    job = state.read(call, training)
    if look == EVERYWHERE:
        copies.look_everywhere(call, about.everyone(state.home(call)))
    elif look:
        name_folder(call, look)
    able, unable, failed = [], [], _just_failed(job, state.folder(call, job.id))
    for way in sorted(everyone(call, job), key=lambda way: way.name == failed):
        if way.cannot:
            unable.append({"name": way.name, "why": way.cannot.told(call.language)["say"]})
        else:
            able.append(told(call, job, way, way.name == failed))
    return Answer({"training": job.id, "ways": able, "cannot": unable}, Next("train_run", {"training": job.id}, call.say("training.next.ways")) if able else None)


def _just_failed(job: state.Training, place: Path) -> str:
    """The trainer a training or a try has just ended with. It stays possible, and the others come first."""
    ended = asdict(job.run) if job.run else (read_json(place / state.TRY / "failed.json") or {}).get("run")
    return ended["trouble"]["facts"].get("name", "") if ended and ended["state"] == "failed" and ended["trouble"] else ""


def goes_without(call: Call, job: state.Training, way: Way, *words: str) -> str:
    """Which of the values this trainer has no name for, in one line. Empty when it takes them all."""
    now = values_of(job, way.about.name)
    what = ", ".join(f"{word} = {now.get(word)}" for word in words or way.left_out)
    return call.say("training.way.without", name=way.name, what=what) if what else ""


def told(call: Call, job: state.Training, way: Way, failed: bool = False) -> dict[str, Any]:
    recipe = Recipe(**job.recipe)
    steps = job.run.total if job.run else recipe.steps(job.a_look, values_of(job, way.about.name, card_size(job) or recipe.smallest_card))[0]
    return {
        "trainer": way.about.name, "name": way.name, "folder": way.folder, "here": way.copy is not None, "bytes": way.bytes,
        "where": call.say("training.way.here") if way.copy else call.say("training.way.fetch", size=told_size(way.bytes)),
        "minutes": max(1, round(steps * way.seconds / 60)) if way.seconds and not card.practising() else None, "gb": round(way.mib / 1024, 1) or None,
        "tested": way.tested, "tested_says": call.say("training.way.failed" if failed else "training.way.rehearsal" if card.practising() else f"training.way.tested.{way.tested}", gb=way.ran_on), "failed": failed,
        "leaves_out": {word: call.say(f"training.why.{word}") for word in way.left_out}, "goes_without": goes_without(call, job, way),
    }


def name_folder(call: Call, folder: str) -> list[copies.Copy]:
    """The trainers in a folder the person names, remembered from then on."""
    there = Path(folder)
    if not there.is_absolute() or not there.is_dir():
        raise Trouble("training_no_folder", given=folder)
    found = copies.at(about.everyone(state.home(call)), there)
    if not found:
        raise Trouble("training_no_trainer_there", Repair("train_ways"), given=folder)
    copies.remember(call, found[0].folder)
    return found


def card_name() -> str:
    """Empty in a rehearsal: no card is at work there."""
    return "" if card.practising() else computer().card.removeprefix("NVIDIA ").removeprefix("GeForce ")


def card_size(job: state.Training) -> int:
    memory = card.memory()
    return job.run.card_gb if job.run else Recipe(**job.recipe).card(memory.total) if memory else 0


def values_of(job: state.Training, trainer: str, size: int = 0) -> dict[str, Any]:
    eased = job.run.eased if job.run else job.tried["eased"] if job.tried else ()
    return values.together(Recipe(**job.recipe).shipped(size or card_size(job), trainer), job.values, *eased)


def everyone(call: Call, job: state.Training, folder: str = "") -> list[Way]:
    """Every way, those that can do it first."""
    base, abouts = job.recipe["base"], about.everyone(state.home(call))
    found = [copies.stand_in(abouts)] if card.practising() else []
    found += [copy for copy in copies.known(call, abouts, folder) if not (card.practising() and copy.about is found[0].about and copy.ours)]
    ways = [_way(call, job, copy.about, copy) for copy in found]
    have = {copy.about.name for copy in found if copy.can(base)}
    ways += [_way(call, job, told, None) for told in abouts.values() if told.name not in have and (told.fetch or all(way.about is not told for way in ways))]
    return sorted(ways, key=lambda way: (way.cannot is not None, way.place))


def chosen(call: Call, job: state.Training) -> Way:
    """The one the person or their AI took, or the best."""
    way = first(call, job)
    if way.cannot:
        raise way.cannot
    return way


def first(call: Call, job: state.Training) -> Way:
    """The same, also when it cannot do it now: its words are shown all the same."""
    hands = job.hands
    if not hands:
        return everyone(call, job)[0]
    folder = hands.get("folder", "")
    gone = Trouble("training_trainer_gone", Repair("train_ways", {"training": job.id}), name=hands["trainer"], folder=folder)
    return next((way for way in everyone(call, job, folder) if way.about.name == hands["trainer"] and way.folder == folder), None) or Way(known(call, hands["trainer"]), None, cannot=gone)


def known(call: Call, trainer: str) -> about.About:
    every = about.everyone(state.home(call))
    name = next((name for name in every if name.casefold() == trainer.strip().casefold()), "")
    if not name:
        raise Trouble("training_unknown_trainer", given=trainer, known=", ".join(every))
    return every[name]


def folder_of(job: state.Training, way: Way) -> str:
    """The name under which that folder is fetched. Empty when this trainer needs none."""
    base = job.recipe["base"]
    return bases()[base][FOLDER] if FOLDER in way.about.bases[base].files and not card.practising() else ""


def _way(call: Call, job: state.Training, told: about.About, copy: copies.Copy | None) -> Way:
    base, name = job.recipe["base"], copy.name if copy else told.name
    if cannot := _cannot(job, told, copy, name):
        return Way(told, copy, cannot=cannot)
    told_values, size = values_of(job, told.name), card_size(job)
    version = copy.version if copy else told.fetch["version"]
    same = {"base": base, "card": card_name(), "gb": size, **measured.shape(told_values)}
    own = measured.closest(measured.lines(state.home(call)), trainer=told.name, version=version, house=copy.house if copy else told.name, **same)
    ran = [asdict(one) for one in told.tried if (one.base, one.version, one.house) == (base, version, copy.house if copy else told.name)]
    line = own or measured.closest(ran, card=same["card"], resolution=same["resolution"]) or {}
    tried = "here" if own else "whole" if any(one["whole"] for one in ran) else "short" if ran else "read"
    # Of one that has to be fetched first only its about.json is there to be asked.
    asked = copy or copies.Copy(told, told.name, Path("-"), Path("-"), None, version, ours=True)
    handed = handing.hand(plan(call, job, asked, state.Run(1, 1, size), strict=False), look_only=True)
    cannot = Trouble("training_copy_lacks_word", Repair("train_ways", {"training": job.id}), name=name, word=handed.lacks[0].split(":")[-1]) if handed.lacks else None
    size_of_it = 0 if copy else trainers.download_bytes(call, trainers.wanted(told.name))
    return Way(told, copy, size_of_it, line.get("seconds", 0), line.get("mib", 0), tried, _ran_on(ran), handed.left_out, cannot)


def _ran_on(ran: list[dict[str, Any]]) -> int:
    return min((one["gb"] for one in ran if one["whole"]), default=0)


def _cannot(job: state.Training, told: about.About, copy: copies.Copy | None, name: str) -> Trouble | None:
    base, again = job.recipe["base"], Repair("train_ways", {"training": job.id})
    if card.practising() and base not in (player := copies.stand_in(about.everyone()).about).bases:
        return Trouble("training_trainer_lacks_base", again, name=player.name, base=base)
    if copy and copy.practice:
        return None
    if _SYSTEM == "windows" and told.systems == ["linux"]:
        return Trouble("training_trainer_linux_only", again, name=name)
    if _SYSTEM not in told.systems:
        return Trouble("training_trainer_other_system", again, name=name, systems=", ".join(system.capitalize() for system in told.systems))
    if base not in told.bases:
        return Trouble("training_trainer_lacks_base", again, name=name, base=base)
    if why := told.why_not(base):
        return Trouble(why, again, name=name, base=base)
    if copy is None:
        return None if told.fetch and any(one.base == base for one in told.tried) else Trouble("training_trainer_not_here", again, name=name, home=told.home)
    if not copy.can(base):
        return Trouble("training_copy_too_old", again, name=name, base=base)
    if copy.python is None:
        return Trouble("training_copy_without_python", again, name=name, folder=str(copy.folder))
    return None


def plan(call: Call, job: state.Training, copy: copies.Copy, run: state.Run, shows: list[dict[str, Any]] | None = None, strict: bool = True) -> trainers.Plan:
    """What the keeper is handed. `strict`: every file of the base has to be there. In a rehearsal the stand-in plays every trainer, so that nobody's own program is started."""
    name = copy.name
    if strict and card.practising():
        copy = copies.stand_in(about.everyone())
    recipe, told = Recipe(**job.recipe), copy.about
    now = values_of(replace(job, run=run), told.name, run.card_gb)
    files = {role: _model_path(call, catalogue()["files"][file]["name"], strict and not copy.practice) for role, file in bases()[recipe.base]["files"].items() if role in told.bases[recipe.base].files}
    if FOLDER in told.bases[recipe.base].files:
        files[FOLDER] = str(trainers.home(call) / bases()[recipe.base][FOLDER])
    return trainers.Plan(
        about=told.place, trainer=told.name, version=copy.version, house=copy.house, base=recipe.base, python=str(copy.python or ""), source=str(copy.source), files=files, title=job.trigger or job.id,
        values=now, total=run.total, save_every=run.save_every, look=one_look(job.a_look, now), pictures=str(state.folder(call, job.id) / "run" / "pictures"),
        keys=recipe.keys(told.name), environment=copy.environment, shows=shows or [], ladder=recipe.ladder, ours=copy.ours, practice=copy.practice, name=name,
    )


def _model_path(call: Call, name: str, strict: bool) -> str:
    folders = {folder for found in call.places.models.values() for folder in found if folder.is_dir()}
    found = next((path for folder in sorted(folders) for path in folder.rglob(name)), None) if strict else None
    if found is None and strict:
        raise Trouble("training_model_missing", Repair("get_ready"), files=name, size="?")
    return str(found or name)
