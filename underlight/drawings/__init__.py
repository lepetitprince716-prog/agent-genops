from importlib import import_module
from typing import Any

from . import desk
from .desk import layers_file

# These bring numpy and Pillow, which the start of a chat does without.
_LATER = {"Laid": "laid"}

__all__ = ["desk", "files", "kept", "layers_file", "nodes", "palette", *_LATER]


def __getattr__(name: str) -> Any:
    if name not in _LATER:
        raise AttributeError(name)
    return getattr(import_module(f".{_LATER[name]}", __name__), name)


def nodes() -> list:
    from .flat_nodes import LayFlats, SaveFlats
    from .line_nodes import ForLines, LinesOver, PictureToLines, SaveLines, TakeDrawing

    return [TakeDrawing, PictureToLines, ForLines, LinesOver, SaveLines, LayFlats, SaveFlats]

