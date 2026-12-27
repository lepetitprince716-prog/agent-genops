from importlib import import_module
from typing import Any

from . import blending, desk, letters
from .desk import opened
from .scene import read as read_stage
from .solids import solids

# These bring numpy and Pillow, which the start of a chat does without.
_LATER = {"seen": "drawing", "picked": "pictures", "figure_in": "setting"}

__all__ = ["blending", "desk", "letters", "nodes", "opened", "pictures", "read_stage", "scene", "solids", *_LATER]


def __getattr__(name: str) -> Any:
    if name not in _LATER:
        raise AttributeError(name)
    return getattr(import_module(f".{_LATER[name]}", __name__), name)


def nodes() -> list:
    from .nodes import SetTheStage, TakePose

    return [SetTheStage, TakePose]

