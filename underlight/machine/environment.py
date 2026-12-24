from __future__ import annotations

import re
from pathlib import Path

from .model import Unknown
from .paths import entries, is_dir, is_file, read_text

# A version is one short word that begins with a digit. Whatever else stands in its place is none.
_VERSION = r"[0-9][0-9A-Za-z.+!_-]{0,59}"
_NAMED = re.compile(rf"""^(?:__version__|version)[ \t]*(?::[ \t]*\w+[ \t]*)?=[ \t]*['"]v?({_VERSION})['"]""", re.M)


def has_python(root: Path) -> bool:
    return any(is_file(root / p) for p in ("pyvenv.cfg", "python.exe", "Scripts/python.exe", "bin/python"))


def python_version(root: Path) -> str | Unknown:
    config = read_text(root / "pyvenv.cfg")
    if config:
        match = re.search(r"^[ \t]*version(?:_info)?[ \t]*=[ \t]*(\d{1,4}(?:\.\d{1,4}){1,3})", config, re.M)
        if match:
            return match[1]
    for entry in entries(root) + entries(root / "lib"):
        match = re.fullmatch(r"python3(\d{1,4})(?:\.dll|\._pth|\.zip)", entry.name, re.I)
        if match:
            return f"3.{match[1]}"
        match = re.fullmatch(r"python(3\.\d{1,4})", entry.name, re.I)
        if match:
            return match[1]
    return Unknown("no version file in the Python folder")


def _site_packages(root: Path) -> Path | None:
    candidates = [root / "Lib" / "site-packages"]
    candidates += [Path(e.path) / "site-packages" for e in entries(root / "lib") if e.name.startswith("python")]
    return next((c for c in candidates if is_dir(c)), None)


def torch_version(root: Path) -> str | Unknown:
    site = _site_packages(root)
    if site is None:
        return Unknown("the Python folder has no site-packages")
    if version := version_in(site / "torch" / "version.py"):
        return version
    for entry in entries(site):
        match = re.fullmatch(rf"torch-({_VERSION})\.dist-info", entry.name, re.I)
        if match:
            return match[1]
    return Unknown("torch is not installed in this Python")


def comfyui_version(code: Path) -> str | Unknown:
    return version_in(code / "comfyui_version.py") or version_in(code / "pyproject.toml") or Unknown("no version file in the ComfyUI folder")


def version_in(file: Path) -> str:
    """The version that a program names in a file of its own. Empty where the file names none."""
    return version_said(read_text(file) or "")


def version_said(text: str) -> str:
    match = _NAMED.search(text)
    return match[1] if match else ""
