"""What this computer measured itself, whoever trained: one line for each way to train on it, in `measured.json` beside the trainings."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .files import alone, read_json, write_json

_SAME = ("trainer", "version", "house", "base", "card", "gb", "resolution", "batch", "gather", "blocks_out", "squeeze")


def lines(trainings: Path) -> list[dict[str, Any]]:
    return read_json(trainings / "measured.json") or []


def remember(trainings: Path, line: dict[str, Any]) -> None:
    """The newest measure of the same way replaces the one before. A short try does not replace a whole training."""
    with alone(trainings / "measured.lock"):
        others = [one for one in lines(trainings) if any(one.get(name) != line.get(name) for name in _SAME)]
        before = [one for one in lines(trainings) if one not in others]
        write_json(trainings / "measured.json", [*others, before[-1] if before and before[-1]["whole"] and not line["whole"] else line])


def shape(values: dict[str, Any]) -> dict[str, Any]:
    """The part of the values that decides how long a step takes and how much memory it needs."""
    return {"resolution": values.get("resolution"), "batch": values.get("batch", 1), "gather": values.get("gather", 1), "blocks_out": values.get("blocks_out", 0), "squeeze": values.get("squeeze", "none")}


def closest(found: Iterable[dict[str, Any]], **wanted: Any) -> dict[str, Any] | None:
    """The newest line that agrees in all that is wanted; a line that is silent about something agrees."""
    fitting = [line for line in found if all(name not in line or line[name] == value for name, value in wanted.items())]
    return max(fitting, key=lambda line: (line["whole"], line["date"]), default=None)
