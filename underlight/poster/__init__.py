from __future__ import annotations

import sys
from importlib import import_module
from typing import Any

from ..cards import posters
from . import browser, desk, getting
from .browser import SYSTEM_FLAGS, BrowserNotFound, RenderError, RenderTimeout, find_browser, one_browser
from .desk import CARD, before_letters
from .faces import Face, faces, missing_letters, script_of, speaking, voices

if sys.platform == "win32":
    from .windows_job import Job

# These bring numpy and Pillow, which the start of a chat does without.
_LATER = {
    "render": "pages", "render_pdf": "pages", "flat_figure": "scene", "read_scene": "scene", "Letters": "setting", "canvas_of": "setting", "laid": "setting",
    "lay_over": "setting", "letters": "setting", "letters_of": "setting", "propose": "setting", "propose_for": "setting", "reword": "setting",
}
__all__ = [
    "CARD", "BrowserNotFound", "Face", "Job", "RenderError", "RenderTimeout", "SYSTEM_FLAGS", "before_letters", "compositions", "desk", "faces", "find_browser", "getting", "missing_letters", "nodes", "one_browser", "open_door", "scene", "script_of", "speaking", "voices", *_LATER,
]


def __getattr__(name: str) -> Any:
    if name not in _LATER:
        raise AttributeError(name)
    return getattr(import_module(f".{_LATER[name]}", __name__), name)


def nodes() -> list:
    from .nodes import KeepLetters, SetLetters

    return [SetLetters, KeepLetters]


def open_door(server: Any) -> None:
    from .door import open_door

    open_door(server)


posters.bring(browser)
