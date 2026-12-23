"""Out of the door: a finished picture for the web, a screen, a print shop or another program."""
from importlib import import_module
from typing import Any

from . import desk
from .desk import can_be_shown

# These bring numpy and Pillow, which the start of a chat does without.
_LATER = {
    "crop_to": "crop", "save": "files", "Proof": "inks", "proof": "inks", "save_cmyk": "inks", "press_pdf": "press", "Shape": "press", "Sheet": "sheet", "print_sheet": "sheet",
    "Target": "targets", "load_targets": "targets",
}
__all__ = ["can_be_shown", "desk", *_LATER]


def __getattr__(name: str) -> Any:
    if name not in _LATER:
        raise AttributeError(name)
    return getattr(import_module(f".{_LATER[name]}", __name__), name)
