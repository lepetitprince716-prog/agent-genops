"""What people who trained before have lying beside their pictures: descriptions, and folders that say how often each is looked at."""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from .words import Form, faults, tidy

SUFFIXES = (".txt", ".caption")
LIST = "metadata.jsonl"
_COUNTED = re.compile(r"^(\d{1,3})_")
_OFTEN = 100
_LARGEST = 20_000_000


def words_of(picture: Path) -> str:
    """The file with the picture's own name first, then the list in its folder or in the one above."""
    for suffix in SUFFIXES:
        for file in (picture.with_suffix(suffix), picture.with_name(picture.name + suffix)):
            if file.is_file() and (text := " ".join(_text(file).split())):
                return text
    return next((text for folder in picture.parents[:2] if (text := _listed(folder).get(picture.relative_to(folder).as_posix()))), "")


def repeats_of(picture: Path) -> int:
    counted = _COUNTED.match(picture.parent.name)
    return min(max(int(counted[1]), 1), _OFTEN) if counted else 1


def _text(file: Path) -> str:
    if file.stat().st_size > _LARGEST:
        return ""
    raw = file.read_bytes()
    for coding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(coding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def _listed(folder: Path) -> dict[str, str]:
    file = folder / LIST
    return _lines(file, file.stat().st_mtime_ns) if file.is_file() else {}


@lru_cache(maxsize=16)
def _lines(file: Path, changed: int) -> dict[str, str]:
    found = {}
    for line in _text(file).splitlines():
        try:
            told = json.loads(line)
            name, text = told["file_name"], next((told[key] for key in ("text", "caption", "prompt") if told.get(key)), "")
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if isinstance(name, str) and isinstance(text, str):
            found[name.replace("\\", "/")] = " ".join(text.split())
    return found


def as_theirs(text: str, form: Form, trigger: str = "") -> dict[str, str]:
    """As if the person had written it here. The word that calls the style is taken off, because it is put before every line again. A language the model does not read waits for their AI."""
    if trigger:
        text = re.sub(rf"^\s*{re.escape(trigger)}(?!\w)[\s,.:]*", "", text, flags=re.I)
    if any(code == "language" for code, _ in faults(text, form)):
        return {"wish": text[:300]}
    return {"words": tidy(text, form), "written_by": "person"} if text.strip() else {}


def common_start(texts: Iterable[str]) -> str:
    """What stands before the first comma in every one of at least three descriptions: often the word that called their old style."""
    texts = [text for text in texts if text]
    (start, count), = Counter(text.split(",")[0].strip() for text in texts).most_common(1) or [("", 0)]
    return start if len(texts) > 2 and count == len(texts) and len(start) < 40 else ""
