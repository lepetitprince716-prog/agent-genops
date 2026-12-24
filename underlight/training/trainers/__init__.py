"""A plan is what a person wants; a trainer is a pair of hands. Everything one trainer needs stands in its own folder."""
from __future__ import annotations

import csv
import importlib
import json
import os
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

from ...hub import Call, Repair, Trouble, settings
from ..files import link, read_json, write, write_json

HERE = Path(__file__).parent
PRACTICE = HERE.parent / "practice"


@dataclass(frozen=True)
class Plan:
    """All a trainer has to know, written to `run/plan.json` so that it can be started again without anybody asking.

    `values` are in our words, `keys` in the trainer's own. `files` are the base's by role. `look` is how many steps one look at all pictures takes.
    The last five belong to one start and are set by `commands`.
    """

    about: str
    trainer: str
    version: str
    house: str
    base: str
    python: str
    source: str
    files: dict[str, str]
    title: str
    values: dict[str, Any]
    total: int
    save_every: int
    look: float
    pictures: str
    keys: dict[str, Any] = field(default_factory=dict)
    environment: dict[str, str] = field(default_factory=dict)
    shows: list[dict[str, Any]] = field(default_factory=list)
    ladder: list[dict[str, Any]] = field(default_factory=list)
    ours: bool = False
    practice: bool = False
    name: str = ""
    here: str = ""
    run: str = ""
    part: int = 0
    resume: str = ""
    begins: int = 0


@dataclass(frozen=True)
class Command:
    words: list[str]
    folder: str
    environment: dict[str, str] = field(default_factory=dict)
    does: Literal["prepare", "train"] = "train"


@dataclass(frozen=True)
class Seen:
    """What the trainer's own files say, in steps of the whole training. `ended` is its word for having come to an end, and is not taken for proof."""

    phase: Literal["starting", "preparing", "training"] = "starting"
    step: int = 0
    seconds_per_step: float = 0
    loss: float = 0
    versions: tuple[tuple[int, str], ...] = ()
    samples: tuple[tuple[int, str], ...] = ()
    resume: str = ""
    resume_step: int = 0
    ended: Literal["", "finished", "stopped", "failed"] = ""
    error: str = ""


from . import about, handing, hearing  # noqa: E402  they build what stands above


def connect(told: about.About) -> ModuleType | None:
    """The part of one of our trainers that data cannot say: any of counts(total, save_every, look), prepare(plan, files), leaves_out(plan), runs(plan, runs), seen(plan, place, part), ask_to_stop(plan, place, part), put_there(plan), as_today(told)."""
    if told.ours and (Path(told.place) / "connect.py").is_file():
        return importlib.import_module(f"{__name__}.{Path(told.place).name}.connect")
    return None


def whole_looks(told: about.About, total: int, save_every: int, look: float) -> tuple[int, int] | None:
    """The looks in all and between two versions, for a trainer that counts in whole looks and not in steps."""
    hands = connect(told)
    return hands.counts(total, save_every, look) if hasattr(hands, "counts") else None


def begin(plan: Plan, place: Path, part: int, resume: str = "", begins: int = 0) -> Plan:
    folder = place / "run" / ("all" if about.read(plan.about).folder == "one" else f"part{part}")
    return replace(plan, here=str(folder), run=str(place / "run"), part=part, resume=resume, begins=begins)


def commands(plan: Plan, place: Path, part: int, resume: str = "", begins: int = 0) -> list[Command]:
    """Writes the settings of this start and says what to run, one after the other."""
    plan = begin(plan, place, part, resume, begins)
    here = Path(plan.here)
    here.mkdir(parents=True, exist_ok=True)
    handed = handing.hand(plan)
    write_json(place / "run" / f"part{part}" / "start.json", {"begins": begins, "resume": resume})
    for name, value in handed.files.items():
        write(here / name, handing.written(name, value))
    told = about.read(plan.about)
    if told.stops:
        _stop_file(told, plan).unlink(missing_ok=True)
    environment = {**({"HF_HOME": f"{plan.run}/hf"} if plan.ours else {}), **handing.filled(plan, plan.environment)}
    return [Command(run["words"], plan.source, environment, run["does"]) for run in handed.runs]


def seen(plan: Plan, place: Path, part: int) -> Seen:
    hands = connect(about.read(plan.about))
    return hands.seen(plan, place, part) if hasattr(hands, "seen") else hearing.hear(plan, place, part)


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    """Ask it to save and end. False when it cannot, or has nothing to save yet, so that it may simply be ended."""
    told = about.read(plan.about)
    hands = connect(told)
    if hasattr(hands, "ask_to_stop"):
        return hands.ask_to_stop(plan, place, part)
    if told.stops is None or hearing.hear(plan, place, part).phase != "training":
        return False
    write(_stop_file(told, begin(plan, place, part)), "")
    return True


def _stop_file(told: about.About, plan: Plan) -> Path:
    return Path(handing.filled(plan, told.stops.touch))


@lru_cache(maxsize=None)
def pins() -> dict[str, Any]:
    return json.loads((HERE / "pins.json").read_text(encoding="utf-8"))


def home(call: Call) -> Path:
    chosen = settings.read(call).get("training", {}).get("trainers_folder")
    return Path(chosen) if chosen else call.places.data / "trainers"


def python_of(folder: Path) -> Path:
    return folder / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def fetched() -> dict[str, dict[str, Any]]:
    """What can be fetched, by name, each with its files, sizes and hashes."""
    return {**{name: _placed(told) for name, told in about.everyone().items() if told.fetch}, "describer": pins()["describer"], **pins().get("parts", {})}


def trainers_to_fetch() -> dict[str, dict[str, Any]]:
    return {name: pin for name, pin in fetched().items() if "source" in pin}


def is_installed(call: Call, name: str) -> bool:
    note = read_json(home(call) / name / "installed.json")
    return bool(note) and name in fetched() and note["version"] == wanted(name)["version"]


def wanted(name: str) -> dict[str, Any]:
    known = fetched()
    if name not in known:
        raise Trouble("training_unknown_trainer", given=name, known=", ".join(known))
    return known[name]


def branches(pin: dict[str, Any]) -> dict[str, str]:
    """Hugging Face's own programs find a snapshot by the name of its branch: those small files with what stands in them."""
    found = (re.match(r"(hub/models--[^/]+)/snapshots/([^/]+)/", file["to"]) for file in pin.get("files", ()))
    return {f"{one[1]}/refs/main": one[2] for one in found if one}


def _placed(told: about.About) -> dict[str, Any]:
    """A list of packages lies in the folder of its trainer, or beside this file when several run with it."""
    own = Path(told.place) / str(told.fetch.get("packages"))
    return {**told.fetch, "packages": str(own if own.is_file() else HERE / own.name)}


def wheels(pin: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return _wheels(Path(pin["packages"]).with_name("wheels.json"))


@lru_cache(maxsize=None)
def _wheels(file: Path) -> dict[str, dict[str, Any]]:
    return json.loads(file.read_text(encoding="utf-8"))


def site(folder: Path) -> Path:
    return folder / "env" / "Lib" / "site-packages"


def python_for(pin: dict[str, Any]) -> dict[str, Any]:
    return pins()["python"][pin.get("python", "3.12")]


def lent(call: Call, pin: dict[str, Any]) -> dict[str, Path]:
    """Wheels another trainer brought already, each with where it lies unpacked. Only between two that run with the same Python."""
    found: dict[str, Path] = {}
    for name, other in trainers_to_fetch().items():
        if python_for(other) == python_for(pin) and is_installed(call, name):
            for file in (wheels(other).keys() & wheels(pin).keys()) - found.keys():
                if _record(site(home(call) / name), file).is_file():
                    found[file] = site(home(call) / name)
    return found


def _record(packages: Path, wheel: str) -> Path:
    return packages / f"{'-'.join(wheel.split('-')[:2])}.dist-info" / "RECORD"


def borrow(there: Path, here: Path, wheel: str) -> None:
    """The files of one package, linked where the disk can. Programs beside them name their own Python and stay behind."""
    for name, *_ in csv.reader(_record(there, wheel).read_text(encoding="utf-8").splitlines()):
        if not name.startswith("..") and (there / name).is_file() and not (here / name).exists():
            link(there / name, here / name)


def download_bytes(call: Call, pin: dict[str, Any]) -> int:
    own = sum(file["bytes"] for file in pin["files"])
    if "source" not in pin:
        return own
    have = lent(call, pin)
    packages = sum(wheel["bytes"] for file, wheel in wheels(pin).items() if file not in have)
    return own + pin["source"]["bytes"] + sum(one["bytes"] for one in pin.get("beside", ())) + pins()["uv"]["bytes"] + python_for(pin)["bytes"] + packages


def needed(call: Call, name: str) -> Path:
    """The folder of this trainer, or the offer to fetch it."""
    if not is_installed(call, name):
        # The keeper loads this file too and stays small without the models.
        from ...models import told_size

        raise Trouble("training_trainer_missing", Repair("get_trainer", {"name": name}), name=name, size=told_size(download_bytes(call, wanted(name))))
    return home(call) / name


def describer(call: Call) -> tuple[Path, Path]:
    """A Python that can run the describer, and the describer's files."""
    trainer = next((name for name in trainers_to_fetch() if is_installed(call, name)), next(iter(trainers_to_fetch())))
    return python_of(needed(call, trainer)), needed(call, "describer")


def environment(**more: str) -> dict[str, str]:
    """Ours without what would lead another Python astray."""
    ours = {name: value for name, value in os.environ.items() if not name.upper().startswith(("PYTHON", "VIRTUAL_ENV", "CONDA", "UV_"))}
    return {**ours, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1", **more}
