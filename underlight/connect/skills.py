"""The skills of the pack, one folder each under `skills/`, given to an AI program that reads such folders."""
from __future__ import annotations

import filecmp
import shutil
import time
from pathlib import Path

from ..hub import places
from .programs import AiProgram

OURS = places.PACK / "skills"


def give(program: AiProgram, ours: Path = OURS) -> list[Path]:
    given = []
    for skill in _each(program, ours):
        target = program.skills / skill.name
        if _same(skill, target):
            continue
        _aside(target)
        shutil.copytree(skill, target)
        given.append(target)
    return given


def there(program: AiProgram, ours: Path = OURS) -> bool:
    """A program that loads its tools late finds the desk only through the description in a skill."""
    each = _each(program, ours)
    return bool(each) and all((program.skills / skill.name / "SKILL.md").is_file() for skill in each)


def take_back(program: AiProgram, ours: Path = OURS) -> None:
    for skill in _each(program, ours):
        _aside(program.skills / skill.name)


def _each(program: AiProgram, ours: Path) -> list[Path]:
    return sorted(p.parent for p in ours.glob("*/SKILL.md")) if program.skills else []


def _same(ours: Path, theirs: Path) -> bool:
    files = [path.relative_to(ours) for path in ours.rglob("*") if path.is_file()]
    return not any(filecmp.cmpfiles(ours, theirs, files, shallow=False)[1:])


def _aside(folder: Path) -> None:
    if folder.exists():
        # Programs look for SKILL.md one folder down, so a set-aside skill rests one level deeper.
        away = folder.parent / ".before-underlight"
        away.mkdir(exist_ok=True)
        stamp = time.strftime("%Y-%m-%d-%H%M%S")
        folder.rename(next(p for n in range(1, 100) if not (p := away / f"{folder.name}.{stamp}-{n}").exists()))
