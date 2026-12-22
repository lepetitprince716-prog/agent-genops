from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

# folders with this in their name are never listed or opened
_OFF_LIMITS = "nsfw"


def allowed(path: Path | str) -> bool:
    return _OFF_LIMITS not in str(path).lower()


def is_file(path: Path) -> bool:
    try:
        return allowed(path) and path.is_file()
    except OSError:
        return False


def is_dir(path: Path) -> bool:
    try:
        return allowed(path) and path.is_dir()
    except OSError:
        return False


def entries(path: Path) -> list[os.DirEntry]:
    if not allowed(path):
        return []
    try:
        with os.scandir(path) as listing:
            return [e for e in listing if allowed(e.name)]
    except OSError:
        return []


def read_text(path: Path, limit: int = 2_000_000) -> str | None:
    if not is_file(path):
        return None
    try:
        with path.open("rb") as handle:
            raw = handle.read(limit)
    except OSError:
        return None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def read_json(path: Path) -> Any:
    text = read_text(path, 8_000_000)
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def key(path: Path | str) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def within(path: Path | str, root: Path | str) -> bool:
    inner, outer = key(path), key(root)
    return inner == outer or inner.startswith(outer.rstrip(os.sep) + os.sep)
