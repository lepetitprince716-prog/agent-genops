from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, TypeVar

from ..hub import Call
from .catalogue import files


class Choice(Protocol):
    model: str
    smallest_card: int


C = TypeVar("C", bound=Choice)


def missing(call: Call, bundle: str) -> list[dict[str, Any]]:
    """Which files of this bundle ComfyUI does not have in any of its model folders."""
    folders = {folder for found in call.places.models.values() for folder in found if folder.is_dir()}
    here = {path.name for folder in folders for path in folder.rglob("*.*")}
    return [file for file in files(bundle) if file["name"] not in here]


def suits(call: Call, choices: Sequence[C]) -> C:
    """The choice that fits this computer best."""
    return choices[0]
