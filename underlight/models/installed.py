from __future__ import annotations

from collections.abc import Iterable

from ..hub import Call


def missing(call: Call, names: Iterable[str]) -> list[str]:
    """Which of these model files this ComfyUI does not have in any of its model folders."""
    folders = {folder for found in call.places.models.values() for folder in found if folder.is_dir()}
    here = {path.name for folder in folders for path in folder.rglob("*.*")}
    return [name for name in names if name not in here]
