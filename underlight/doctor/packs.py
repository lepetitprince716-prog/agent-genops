"""Node packs that did not load, lie one folder too deep, are there twice, or change what others do."""
from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from pathlib import Path

from ..hub import Handed, Repair, Trouble
from . import aside
from .around import Around
from .checks import Wrong, check, mendable
from .mending import Done, mends

_MISSING = re.compile(r"No module named '([^']+)'")

theirs = Handed("packs")


@check("packs")
def packs(around: Around) -> Iterator[Wrong]:
    failed = around.start.failed if around.start else {}
    names: dict[str, str] = {}
    for name, path in around.packs.items():
        if inner := _one_too_deep(path):
            yield _wrong("pack_too_deep", name, inner=inner.name)
        elif name in failed:
            missing = _MISSING.search(failed[name])
            if missing:
                yield _without_module(around, name, missing[1])
            else:
                yield _wrong("pack_not_loading", name, said=failed[name])
        own = _own_name(path)
        if own in names:
            newer, older = sorted((name, names[own]), key=lambda n: _changed(around.packs[n]), reverse=True)
            yield _wrong("pack_twice", older, other=newer)
        names.setdefault(own, name)


@mends("answer_ended_comfy", "comfy_ended_in_pack", "pack_misses_module", "offered_pack_misses_module", "pack_not_loading", "pack_twice", "pack_in_the_way", asks=True)
def put_aside(around: Around, wrong: Wrong) -> Done:
    with aside.changing(around.call, wrong.id) as hand:
        hand.off(around.packs[wrong.about], ".disabled")
    return Done("pack_aside", {"pack": wrong.about}, later="restart" if around.running and _loaded(around, wrong.about) else "")


@mends("pack_too_deep")
def lift(around: Around, wrong: Wrong) -> Done:
    path = around.packs[wrong.about]
    with aside.changing(around.call, wrong.id) as hand:
        outer = hand.off(path, ".disabled")
        hand.move(outer / wrong.trouble.facts["inner"], path)
    return Done("pack_lifted", {"pack": wrong.about}, later="restart" if around.running else "")


def out_of_use(around: Around, code: str, pack: str) -> Repair:
    """How a pack is put out of use. One that came through our list is taken back there, because its folder belongs to a set."""
    path = around.packs[pack]
    if _in_a_set(around, path):
        return Repair("take_back_pack", {"pack": path.parent.parent.name})
    return Repair("repair", {"id": f"{code}:{pack}"})


def _in_a_set(around: Around, path: Path) -> bool:
    return path.is_relative_to(around.call.places.data / "packs")


def _without_module(around: Around, name: str, module: str) -> Wrong:
    path = around.packs[name]
    offer = None if _in_a_set(around, path) or not theirs else theirs.offer_for(theirs.known(path))
    if offer:
        code = "offered_pack_misses_module"
        return Wrong(Trouble(code, Repair("add_pack", {"pack": offer.id}), Repair("repair", {"id": f"{code}:{name}"}), pack=name, module=module), "spoils", name)
    listed = (path / "requirements.txt").is_file()
    needs = {"text": "doctor.its_requirements", "pack": name} if listed else module
    return _wrong("pack_misses_module", name, module=module, needs=needs, python=around.last.python if around.last else "python")


def _wrong(code: str, pack: str, **facts: str) -> Wrong:
    return mendable(code, "slows" if code == "pack_twice" else "spoils", pack, pack=pack, **facts)


def _one_too_deep(path: Path) -> Path | None:
    if path.is_file() or (path / "__init__.py").exists():
        return None
    inner = [p for p in path.iterdir() if p.is_dir() and not p.name.startswith((".", "__"))]
    return inner[0] if len(inner) == 1 and (inner[0] / "__init__.py").exists() else None


def _own_name(path: Path) -> str:
    """What the pack calls itself, or its folder name without the endings that downloads add."""
    try:
        found = re.search(r'^name\s*=\s*"([^"]+)"', (path / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    except (OSError, UnicodeDecodeError):
        found = None
    plain = found[1] if found else re.sub(r"([-_ ](main|master|copy)|[- ]*\(\d+\)|[- ]v?\d+(\.\d+)+)+$", "", path.stem if path.is_file() else path.name, flags=re.I)
    return re.sub(r"[-_ ]", "", plain).lower()


def _changed(path: Path) -> float:
    entry = path / "__init__.py"
    return (entry if entry.exists() else path).stat().st_mtime


def _loaded(around: Around, pack: str) -> bool:
    nodes = sys.modules.get("nodes")
    return any(Path(name).name == pack.removesuffix(".py") for name in getattr(nodes, "LOADED_MODULE_DIRS", {})) if nodes else True
