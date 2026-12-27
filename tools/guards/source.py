"""What the scans share: the files Git knows, and their trees."""
from __future__ import annotations

import ast
import subprocess
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[2]


@cache
def files(*patterns: str) -> list[Path]:
    """Files of this checkout, also new ones that are not added yet."""
    told = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *patterns], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=60, check=True).stdout
    return [path for path in (ROOT / name for name in sorted({*told.split("\0")} - {""})) if path.is_file()]


_trees: dict[Path, ast.Module] = {}
_parsing = Lock()


def tree(path: Path) -> ast.Module:
    """Parsed once for all scans, which run side by side."""
    with _parsing:
        if path not in _trees:
            _trees[path] = ast.parse(path.read_text(encoding="utf-8-sig"), str(path))
        return _trees[path]


def name(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def is_test(path: Path) -> bool:
    return path.name.startswith("test_") or path.name in {"pretend.py", "conftest.py"} or "tests" in path.relative_to(ROOT).parts


def python(tests: bool | None = None) -> Iterator[tuple[Path, ast.Module]]:
    for path in files("*.py"):
        if tests is None or is_test(path) is tests:
            yield path, tree(path)


def dotted(node: ast.AST) -> str:
    """`a.b.c` of an expression, with `()` for a call on the way."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        return f"{dotted(node.func)}()"
    return ""


def calls(node: ast.AST) -> Iterator[ast.Call]:
    return (one for one in ast.walk(node) if isinstance(one, ast.Call))


def given(call: ast.Call, name: str) -> ast.expr | None:
    return next((one.value for one in call.keywords if one.arg == name), None)
