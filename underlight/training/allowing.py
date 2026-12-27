"""Whose programs may run. Ours may. One from a folder of the person's only once they said yes to this folder, this Python and this program."""
from __future__ import annotations

from typing import Any

from ..hub import Call, Repair, Trouble, settings
from . import card
from .trainers.copies import Copy

_KEPT = 40


def facts(copy: Copy, *bases: str) -> dict[str, Any]:
    """What the person reads before they decide."""
    told = copy.about
    beside = {run["words"][1] for run in told.runs if len(run["words"]) > 1 and not run["words"][1].startswith("{")}
    programs = {told.bases[base].program for base in bases or told.bases} | beside
    return {"name": told.name, "programs": ", ".join(sorted(programs)), "folder": str(copy.folder), "python": str(copy.python) if copy.python else {"text": "training.connect.no_python"}}


def question(copy: Copy, base: str, call: Call) -> dict[str, Any] | None:
    """The facts of the question, or None where nothing needs asking."""
    asked = facts(copy, base)
    return None if copy.ours or copy.practice or card.practising() or _known(call, asked) else asked


def keep(call: Call, read: dict[str, Any]) -> None:
    there = [one for one in _all(call) if (one["folder"], one["python"]) != (read["folder"], read["python"])]
    settings.change(call, "training", allowed=[{name: read[name] for name in ("folder", "python", "programs")}, *there][:_KEPT])


def gate(call: Call, copy: Copy, base: str, training: str) -> None:
    """Before a program is started. A yes counts for what was read, so another trainer taken meanwhile is asked about anew."""
    if (asked := question(copy, base, call)) is None:
        return
    if not call.agreed or call.read != asked:
        raise Trouble("training_other_trainer", Repair("train_run", {"training": training}), name=copy.name)
    keep(call, asked)


def _all(call: Call) -> list[dict[str, Any]]:
    return settings.read(call).get("training", {}).get("allowed", [])


def _known(call: Call, asked: dict[str, Any]) -> bool:
    return any((one["folder"], one["python"]) == (asked["folder"], asked["python"]) and set(asked["programs"].split(", ")) <= set(one["programs"].split(", ")) for one in _all(call))
