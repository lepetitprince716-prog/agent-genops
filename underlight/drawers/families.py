"""Kinds of base model, told apart by the sizes of their weights.

`python drawers learn <id> <name> <model file>`, in the folder of the pack, writes a kind down from one of its files, or adds a
file that names its weights in another way to a kind that is known.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import blocks, header
from .blocks import Blocks, Size

_FILE = Path(__file__).with_name("families.json")
_NUMBER = re.compile(r"\d+")
_LAYER = re.compile(r"^(?:blocks|layers|double_blocks|transformer_blocks)_(\d+)_")


@dataclass(frozen=True)
class Family:
    """`layers` is how many layers its files have, 0 where that says nothing. `files` are those of `models.json` that belong to it."""

    id: str
    name: str
    sizes: dict[str, frozenset[Size]] = field(repr=False)
    layers: int = 0
    files: tuple[str, ...] = ()


@lru_cache(maxsize=None)
def families() -> dict[str, Family]:
    told = json.loads(_FILE.read_text(encoding="utf-8"))
    return {id: Family(
        id, one["name"], {name: frozenset((out, into) for out, into in sizes) for name, sizes in one["sizes"].items()}, one.get("layers", 0), tuple(one.get("files", ())),
    ) for id, one in told.items()}


def layers(of: Blocks) -> int:
    return 1 + max((int(found[1]) for name in of if (found := _LAYER.match(name))), default=-1)


def share(of: Blocks, family: Family) -> float:
    """How much of this the family has a place for."""
    return sum(size in family.sizes.get(_NUMBER.sub("N", name), ()) for name, size in of.items()) / len(of) if of else 0


def nearest(of: Blocks) -> Family | None:
    """The kind of base model these sizes belong to, if there is no doubt. Between kinds that differ only in depth, the depth decides."""
    shares = {id: share(of, family) for id, family in families().items()}
    fitting = [families()[id] for id, part in shares.items() if part >= 0.95 and part == max(shares.values())]
    deep = layers(of)
    same = [family for family in fitting if family.layers == deep]
    return (same or fitting or [None])[0]


def learn(id: str, name: str, file: Path) -> str:
    found = header.read(file)
    if found is None:
        raise SystemExit(f"{file} is not there or has no header to learn from")
    if blocks.of_style(found.sizes)[0]:
        raise SystemExit(f"{file} is a style. A kind is learnt from a base model")
    sizes: dict[str, set[Size]] = {}
    of = blocks.of_base(found.sizes)
    for block, size in of.items():
        sizes.setdefault(_NUMBER.sub("N", block), set()).add(size)
    told = json.loads(_FILE.read_text(encoding="utf-8")) if _FILE.exists() else {}
    before = told.setdefault(id, {"name": name, "layers": layers(of), "sizes": {}})
    for block, known in before["sizes"].items():
        sizes.setdefault(block, set()).update((out, into) for out, into in known)
    before |= {"name": name, "sizes": {block: sorted(found) for block, found in sorted(sizes.items())}}
    lines = ",\n".join(f" {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}" for key, value in told.items())
    _FILE.write_text(f"{{\n{lines}\n}}\n", encoding="utf-8", newline="\n")
    return f"{name} stands in {_FILE} now. ComfyUI knows it after a restart."


def main(words: list[str]) -> None:
    if len(words) != 4 or words[0] != "learn":
        raise SystemExit("python drawers learn <id> <name> <model file>")
    print(learn(words[1], words[2], Path(words[3])))
