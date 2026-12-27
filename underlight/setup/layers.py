"""How the parts of the pack lean on each other, read from their files."""
from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any

PACK = Path(__file__).resolve().parents[1]
BUILDERS = ("dev/", "check.py", "setup/build_zip.py", "setup/each_alone.py", "setup/renew_copy.py", "setup/first_look/", "cards/tour/", "editor/ruler/", "hub/walk.py", "poster/quick/")
"""What only somebody who builds the pack needs."""


@dataclass(frozen=True)
class Taken:
    """`name` taken from `inner` of `part`, at one line."""

    file: Path
    line: int
    part: str
    inner: tuple[str, ...]
    name: str

    @property
    def by(self) -> str:
        return self.file.relative_to(PACK).parts[0]

    @property
    def in_a_test(self) -> bool:
        return self.file.name.startswith("test_") or "tests" in self.file.parts

    def __str__(self) -> str:
        return f"{self.file.relative_to(PACK).as_posix()}:{self.line}"


class Pack:
    @cached_property
    def parts(self) -> set[str]:
        return {path.parent.name for path in PACK.glob("*/__init__.py")}

    @cached_property
    def layers(self) -> dict[str, int]:
        """How high each part stands. The first row of the table is the highest."""
        rows = re.findall(r"^\| (`[^|]+) \|", (PACK / "ARCHITECTURE.md").read_text("utf-8").partition("## Layers")[2].partition("\n## ")[0], re.M)
        return {part: height for height, row in enumerate(reversed(rows)) for part in re.findall(r"`(\w+)`", row)}

    @cached_property
    def imports(self) -> list[Taken]:
        return [taken for part in sorted(self.parts) for file in sorted((PACK / part).rglob("*.py")) for taken in self._in(file)]

    def _in(self, file: Path) -> Iterator[Taken]:
        folder = file.relative_to(PACK).parts[:-1]
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom):
                said = tuple(node.module.split(".")) if node.module else ()
                if not node.level and said[:1] != ("underlight",):
                    continue
                start = (*folder[: len(folder) - node.level + 1], *said) if node.level else said[1:]
                paths = [(*start, one.name) for one in node.names]
            elif isinstance(node, ast.Import):
                paths = [tuple(one.name.split("."))[1:] for one in node.names if one.name.startswith("underlight.")]
            else:
                continue
            for part, *inner in paths:
                if part in self.parts and part != folder[0]:
                    yield Taken(file, node.lineno, part, tuple(inner[:-1]), inner[-1] if inner else "")

    def given(self, part: str) -> set[str]:
        """The names in `__all__`, where every other part can see what it may rely on."""
        for node in ast.parse((PACK / part / "__init__.py").read_text("utf-8")).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "__all__":
                return {one.value for one in ast.walk(node.value) if isinstance(one, ast.Constant)} | self._later(part)
        return set()

    def _later(self, part: str) -> set[str]:
        for node in ast.parse((PACK / part / "__init__.py").read_text("utf-8")).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_LATER":
                return {one.value for one in node.value.keys}
        return set()

    @cached_property
    def _leans_on(self) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {part: set() for part in self.parts}
        for taken in self.imports:
            if not taken.in_a_test and not is_for_builders(taken.file):
                found[taken.by].add(taken.part)
        return found

    def below(self, part: str) -> set[str]:
        """All a part leans on, however far down."""
        found, open_ = set(), [part]
        while open_:
            for one in self._leans_on[open_.pop()] - found:
                found.add(one)
                open_.append(one)
        return found

    @cached_property
    def nodes(self) -> dict[str, str]:
        """The part behind each node of ours."""
        return {name: file.relative_to(PACK).parts[0] for file, text in self._code for name in re.findall(r'node_id="(\w+)"', text)}

    @cached_property
    def kinds(self) -> dict[str, set[str]]:
        """What a card can take, and the parts that know how."""
        found: dict[str, set[str]] = {}
        for file, text in self._code:
            for name in re.findall(r'\bkind\((?:takes=)?"(\w+)"', text):
                found.setdefault(name, set()).add(file.relative_to(PACK).parts[0])
        return found

    @cached_property
    def cards(self) -> dict[str, dict[str, Any]]:
        """Every card with its part, all parts it needs to be drawn, and the everyday words for what it does."""
        found = {}
        for path in sorted((PACK / "cards").glob("*/card.json")):
            card = json.loads(path.read_text("utf-8"))
            kinds = {node["class_type"] for graph in path.parent.glob("graphs/*.json") for name, node in json.loads(graph.read_text("utf-8")).items() if name != "_sheet"}
            needs = {self.nodes[kind] for kind in kinds if kind in self.nodes}
            needs |= {part for what in card["takes"].values() if what in self.kinds and card["part"] not in self.kinds[what] for part in self.kinds[what]}
            wishes = path.with_name("wishes.json")
            said = {word.casefold() for words in json.loads(wishes.read_text("utf-8")).values() for word in words} if wishes.is_file() else set()
            found[card["id"]] = {"id": card["id"], "part": card["part"], "needs": needs - {card["part"]}, "wishes": said}
        return found

    def with_all(self, parts: Iterable[str], drawing: bool = True) -> set[str]:
        """These parts and what they lean on. `drawing` counts what their cards need too."""
        asked, found = set(parts), set(parts)
        if drawing:
            found |= {part for card in self.cards.values() if card["part"] in asked for part in card["needs"]}
        return found.union(*(self.below(part) for part in found))

    @cached_property
    def _code(self) -> list[tuple[Path, str]]:
        return [(file, file.read_text("utf-8")) for part in sorted(self.parts) for file in sorted((PACK / part).rglob("*.py")) if not is_for_builders(file) and not file.name.startswith("test_") and "tests" not in file.parts]


@lru_cache(maxsize=1)
def pack() -> Pack:
    return Pack()


@lru_cache(maxsize=None)
def is_for_builders(file: Path) -> bool:
    return file.relative_to(PACK).as_posix().startswith(BUILDERS)
