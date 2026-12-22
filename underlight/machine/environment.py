from __future__ import annotations

import re
from pathlib import Path

from .model import Unknown
from .paths import entries, is_dir, is_file, read_text


def has_python(root: Path) -> bool:
    return any(is_file(root / p) for p in ("pyvenv.cfg", "python.exe", "Scripts/python.exe", "bin/python"))


def python_version(root: Path) -> str | Unknown:
    config = read_text(root / "pyvenv.cfg")
    if config:
        match = re.search(r"^\s*version(?:_info)?\s*=\s*(\d+(?:\.\d+)+)", config, re.M)
        if match:
            return match[1]
    for entry in entries(root) + entries(root / "lib"):
        match = re.fullmatch(r"python3(\d+)(?:\.dll|\._pth|\.zip)", entry.name, re.I)
        if match:
            return f"3.{match[1]}"
        match = re.fullmatch(r"python(3\.\d+)", entry.name, re.I)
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
    text = read_text(site / "torch" / "version.py")
    if text:
        match = re.search(r"""^__version__\s*(?::\s*\w+\s*)?=\s*['"]([^'"]+)['"]""", text, re.M)
        if match:
            return match[1]
    for entry in entries(site):
        match = re.fullmatch(r"torch-(.+)\.dist-info", entry.name, re.I)
        if match:
            return match[1]
    return Unknown("torch is not installed in this Python")


def comfyui_version(code: Path) -> str | Unknown:
    for name, pattern in (
        ("comfyui_version.py", r"""^__version__\s*=\s*['"]([^'"]+)['"]"""),
        ("pyproject.toml", r"""^version\s*=\s*['"]([^'"]+)['"]"""),
    ):
        text = read_text(code / name)
        if text:
            match = re.search(pattern, text, re.M)
            if match:
                return match[1]
    return Unknown("no version file in the ComfyUI folder")
