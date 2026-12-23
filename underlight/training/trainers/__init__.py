from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol

from ...hub import Call, Repair, Trouble, settings
from ..files import link, read_json

HERE = Path(__file__).parent
PRACTICE = HERE.parent / "practice"


@dataclass(frozen=True)
class Plan:
    """All a trainer has to know, written to `run/plan.json` so that it can be started again without anybody asking."""

    recipe: dict[str, Any]
    python: str
    source: str
    files: dict[str, str]
    title: str
    total: int
    save_every: int
    settings: dict[str, Any]
    resolution: int
    shows: list[dict[str, Any]] = field(default_factory=list)
    device: Literal["cuda", "cpu"] = "cuda"
    practice: bool = False


@dataclass(frozen=True)
class Command:
    words: list[str]
    folder: str
    environment: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Seen:
    """What the trainer's own files say. `ended` is its word for having come to an end, and is not taken for proof."""

    phase: Literal["starting", "training"] = "starting"
    step: int = 0
    seconds_per_step: float = 0
    loss: float = 0
    versions: tuple[tuple[int, str], ...] = ()
    samples: tuple[tuple[int, str], ...] = ()
    resume: str = ""
    resume_step: int = 0
    ended: Literal["", "finished", "stopped", "failed"] = ""
    error: str = ""


class Trainer(Protocol):
    """`place` is the training's folder, `part` counts its starts. Every part writes into its own folder `run/part<n>`."""

    def command(self, plan: Plan, place: Path, part: int, resume: str, step: int) -> Command: ...

    def seen(self, plan: Plan, place: Path, part: int) -> Seen: ...

    def ask_to_stop(self, plan: Plan, place: Path, part: int) -> bool:
        """Ask it to save and end. False when it has nothing to save yet, so that it may simply be ended."""


def adapter(name: str) -> Trainer:
    from . import moss_thin_core, sd_scripts

    return {"sd-scripts": sd_scripts, "moss-thin-core": moss_thin_core}[name]


@lru_cache(maxsize=None)
def pins() -> dict[str, Any]:
    return json.loads((HERE / "pins.json").read_text(encoding="utf-8"))


def home(call: Call) -> Path:
    chosen = settings.read(call).get("training", {}).get("trainers_folder")
    return Path(chosen) if chosen else call.places.data / "trainers"


def python_of(folder: Path) -> Path:
    return folder / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def is_installed(call: Call, name: str) -> bool:
    note = read_json(home(call) / name / "installed.json")
    return bool(note) and note["version"] == wanted(name)["version"]


def wanted(name: str) -> dict[str, Any]:
    known = {**pins()["trainers"], "describer": pins()["describer"]}
    if name not in known:
        raise Trouble("training_unknown_trainer", given=name, known=", ".join(known))
    return known[name]


@lru_cache(maxsize=None)
def wheels() -> dict[str, dict[str, Any]]:
    return json.loads((HERE / "wheels.json").read_text(encoding="utf-8"))


def lender(call: Call, pin: dict[str, Any]) -> Path | None:
    """The folder of a trainer that is here already and runs with the same packages."""
    return next((home(call) / name for name, other in pins()["trainers"].items() if other is not pin and other["packages"] == pin.get("packages") and is_installed(call, name)), None)


def download_bytes(call: Call, pin: dict[str, Any]) -> int:
    own = sum(file["bytes"] for file in pin["files"])
    if "source" not in pin:
        return own
    return own + pin["source"]["bytes"] + pins()["uv"]["bytes"] + pins()["python"]["bytes"] + (0 if lender(call, pin) else pin["packages_bytes"])


def needed(call: Call, name: str) -> Path:
    """The folder of this trainer, or the offer to fetch it."""
    if not is_installed(call, name):
        raise Trouble("training_trainer_missing", Repair("get_trainer", {"name": name}), name=name, size=f"{download_bytes(call, wanted(name)) / 1e9:.1f}")
    return home(call) / name


def describer(call: Call) -> tuple[Path, Path]:
    """A Python that can run the describer, and the describer's files."""
    trainer = next((name for name in pins()["trainers"] if is_installed(call, name)), "sd-scripts")
    return python_of(needed(call, trainer)), needed(call, "describer")


def environment(**more: str) -> dict[str, str]:
    """Ours without what would lead another Python astray."""
    ours = {name: value for name, value in os.environ.items() if not name.upper().startswith(("PYTHON", "VIRTUAL_ENV", "CONDA", "UV_"))}
    return {**ours, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1", **more}
