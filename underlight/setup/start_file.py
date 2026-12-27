"""What a person double-clicks: `Underlight.bat` beside our own ComfyUI, and a shortcut to it."""
from __future__ import annotations

import sys
from pathlib import Path, PureWindowsPath

from ..hub import Call, settings
from ..machine import shortcuts
from . import shortcut
from .placing import ComfyUI

NAME = "Underlight.bat"
LINK = "Underlight Sketchiii.lnk"
_TEXT = """@echo off
title Underlight Sketchiii
"%~dp0{python}" -s "%~dp0{script}"
"""


def write(comfyui: ComfyUI, about: str, links_in: Path | None) -> list[Path]:
    """Beside the portable folder, with paths that stay right when the whole folder is moved."""
    home = comfyui.root.parent
    python = (comfyui.root / "python_embeded" / "python.exe").relative_to(home)
    script = (comfyui.pack / "setup" / "start_here.py").relative_to(home)
    start = home / NAME
    # Written in ASCII so that every code page reads it the same way.
    start.write_bytes(_TEXT.format(python=PureWindowsPath(python), script=PureWindowsPath(script)).replace("\n", "\r\n").encode("ascii"))
    made = [start]
    if links_in and sys.platform == "win32":
        shortcut.write(links_in / LINK, start, about, comfyui.pack / "setup" / "underlight.ico")
        made.append(links_in / LINK)
    return made


def made(call: Call) -> list[Path]:
    noted = [path for text in settings.read(call).get("setup", {}).get("made", []) if (path := Path(text)).is_file()]
    # A second Underlight may have put its own shortcut in the place of ours.
    return [path for path in noted if path.suffix != ".lnk" or any(str(start) in shortcuts.read(path) for start in noted if start.name == NAME)]


def note(call: Call, paths: list[Path]) -> None:
    settings.change(call, "setup", made=[str(path) for path in paths])


