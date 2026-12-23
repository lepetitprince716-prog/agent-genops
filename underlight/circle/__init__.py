from importlib import import_module
from typing import Any

from . import bringing, desk

# These bring numpy and Pillow, which the start of a chat does without.
_LATER = {"Box": "area", "GRID": "area", "stretched": "meeting", "file_of": "origin", "texts_of": "origin", "Pixels": "pixels"}

__all__ = ["area", "bringing", "cutting", "desk", "marks", "meeting", "nodes", "pixels", *_LATER]


def __getattr__(name: str) -> Any:
    if name not in _LATER:
        raise AttributeError(name)
    return getattr(import_module(f".{_LATER[name]}", __name__), name)


def nodes() -> list:
    from .cutting import CutOutPlace, KeepTheRest, PutBack, PutBackWhatChanged, Redraw

    return [CutOutPlace, Redraw, PutBack, PutBackWhatChanged, KeepTheRest]

