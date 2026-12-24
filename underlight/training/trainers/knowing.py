"""Which words a copy of a trainer takes, read out of its source text. Nothing of it is run."""
from __future__ import annotations

import ast
import json
import warnings
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Known:
    name: str
    kind: str = ""
    default: Any = None
    choices: tuple[Any, ...] = ()


_State = tuple[int, int]
_read: ContextVar[dict[Path, _State]] = ContextVar("read")
_kept: dict[tuple[Path, str], tuple[dict[Path, _State], dict[str, Known]]] = {}


def words(root: Path, places: list[dict[str, Any]], program: str) -> dict[str, Known]:
    """Empty when the text tells nothing: then nothing may be left out because of it. Kept until one of the files it was read from changes: people update a trainer while ComfyUI runs."""
    asked = root, json.dumps(places).replace("{program}", program)
    read, found = _kept.get(asked, ({}, {}))
    if not read or any(_state(path) != then for path, then in read.items()):
        read = {}
        before = _read.set(read)
        try:
            found = _words(root, json.loads(asked[1]))
        finally:
            _read.reset(before)
        _kept[asked] = read, found
    return found


def _state(path: Path) -> _State:
    try:
        there = path.stat()
        return there.st_mtime_ns, there.st_size
    except OSError:
        return 0, 0


def _reads(path: Path) -> _State:
    state = _state(path)
    if (read := _read.get(None)) is not None:
        read[path] = state
    return state


def _words(root: Path, places: list[dict[str, Any]]) -> dict[str, Known]:
    found: dict[str, Known] = {}
    for pattern in (pattern for place in places for where in place.values() if isinstance(where, list) for pattern in where if "*" in pattern):
        _reads((root / pattern).parent)
    for place in places:
        for reader, where in place.items():
            if reader == "follows":
                known = _follow(root, where)
            elif reader == "asks_in":
                known = (word for file, classes in where.items() for word in _asks_in(root / file, classes))
            else:
                known = (word for pattern in where for file in sorted(root.glob(pattern)) for word in READERS[reader](file))
            for word in known:
                found.setdefault(word.name, word)
    return found


def _tree(file: Path) -> ast.Module | None:
    try:
        return _parsed(file, _reads(file))
    except (OSError, SyntaxError, ValueError):
        return None


@lru_cache(maxsize=256)
def _parsed(file: Path, state: _State) -> ast.Module:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(file.read_text(encoding="utf-8-sig", errors="replace"))


def _calls(tree: ast.AST) -> Iterator[ast.Call]:
    return (node for node in ast.walk(tree) if isinstance(node, ast.Call))


def _plain(node: ast.AST | None) -> Any:
    try:
        return ast.literal_eval(node) if node is not None else None
    except (ValueError, TypeError, SyntaxError):
        return None


def _argument(call: ast.Call) -> Known | None:
    if not isinstance(call.func, ast.Attribute) or call.func.attr != "add_argument":
        return None
    names = [_plain(one) for one in call.args]
    name = next((one for one in names if isinstance(one, str) and one.startswith("--")), None)
    if name is None:
        return None
    given = {one.arg: one.value for one in call.keywords if one.arg}
    kind = getattr(given.get("type"), "id", "") or ("bool" if str(_plain(given.get("action"))).startswith("store_") else "str")
    choices = _plain(given.get("choices"))
    return Known(_plain(given.get("dest")) or name[2:].replace("-", "_"), "list" if "nargs" in given else kind, _plain(given.get("default")), tuple(choices) if isinstance(choices, (list, tuple)) else ())


def _argparse(file: Path) -> Iterator[Known]:
    if tree := _tree(file):
        yield from filter(None, map(_argument, _calls(tree)))
        yield from _looped(tree)


def _looped(tree: ast.Module) -> Iterator[Known]:
    """for k in ("title", "tags"): parser.add_argument(f"--metadata_{k}")"""
    for loop in (node for node in ast.walk(tree) if isinstance(node, ast.For) and isinstance(node.target, ast.Name)):
        values = _plain(loop.iter)
        for call in _calls(loop) if isinstance(values, (list, tuple)) else ():
            if isinstance(call.func, ast.Attribute) and call.func.attr == "add_argument" and call.args and isinstance(call.args[0], ast.JoinedStr):
                for value in values:
                    name = "".join(str(part.value) if isinstance(part, ast.Constant) else str(value) for part in call.args[0].values)
                    if name.startswith("--"):
                        yield Known(name[2:].replace("-", "_"))


def _fields(file: Path) -> Iterator[Known]:
    for node in ast.walk(_tree(file) or ast.Module([], [])):
        if isinstance(node, ast.ClassDef):
            for line in node.body:
                if isinstance(line, ast.AnnAssign) and isinstance(line.target, ast.Name):
                    yield Known(line.target.id, ast.unparse(line.annotation), _plain(line.value))


def _defaults(file: Path) -> Iterator[Known]:
    for node in ast.walk(_tree(file) or ast.Module([], [])):
        if isinstance(node, ast.Tuple) and len(node.elts) > 1 and isinstance(name := _plain(node.elts[0]), str) and name.isidentifier():
            yield Known(name, default=_plain(node.elts[1]))


def _asks(file: Path) -> Iterator[Known]:
    """`told.get("x", 1)`, `told["x"]` and `"x" in told`."""
    yield from _asked(_tree(file) or ast.Module([], []))


def _asks_in(file: Path, classes: list[str]) -> Iterator[Known]:
    """Only what these classes ask for: the same word may mean nothing in the class beside them."""
    for node in ast.walk(_tree(file) or ast.Module([], [])):
        if isinstance(node, ast.ClassDef) and node.name in classes:
            yield from _asked(node)


def _asked(tree: ast.AST) -> Iterator[Known]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("get", "pop") and node.args and isinstance(name := _plain(node.args[0]), str):
            yield Known(name, default=_plain(node.args[1]) if len(node.args) > 1 else None)
        elif isinstance(node, ast.Subscript) and isinstance(name := _plain(node.slice), str) or isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.In, ast.NotIn)) and isinstance(name := _plain(node.left), str):
            yield Known(name)


def _says(file: Path) -> Iterator[Known]:
    """Every text that stands in the file: for names of values, which no parser lists."""
    for node in ast.walk(_tree(file) or ast.Module([], [])):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 60:
            yield Known(node.value)


def _named(file: Path) -> Iterator[Known]:
    """Calls that describe one setting each: `Field(name="rank", arg_name="--rank", default_value=16)`. One that has to be told says no default, and one without a flag is not taken from a file."""
    for call in _calls(_tree(file) or ast.Module([], [])):
        given = {one.arg: one.value for one in call.keywords if one.arg}
        if isinstance(flag := _plain(given.get("arg_name")), str) and flag.startswith("--"):
            yield Known(flag[2:].replace("-", "_"), default=_plain(given.get("default_value")))


def _schema(file: Path) -> Iterator[Known]:
    def inside(node: Any) -> Iterator[Known]:
        if isinstance(node, dict):
            for name, told in node["properties"].items() if isinstance(node.get("properties"), dict) else ():
                if isinstance(told, dict):
                    yield Known(name, str(told.get("type", "")), told.get("default"), tuple(told.get("enum", ())))
        for one in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
            yield from inside(one)

    _reads(file)
    try:
        yield from inside(json.loads(file.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError):
        return


READERS = {"argparse": _argparse, "fields": _fields, "defaults": _defaults, "asks": _asks, "named": _named, "says": _says, "schema": _schema}


def _follow(root: Path, program: str) -> Iterator[Known]:
    """Only what this program takes: begins there and goes into each function that is handed the parser or makes one."""
    todo, seen = [(root / program, "")], set()
    while todo:
        file, name = todo.pop()
        if (file, name) in seen or (tree := _tree(file)) is None:
            continue
        seen.add((file, name))
        imported, functions = _imported(root, file, tree), {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        if name and name not in functions:
            if name in imported:
                todo.append(imported[name])
            continue
        inside = [functions[name]] if name else [node for node in tree.body if not isinstance(node, (ast.FunctionDef, ast.ClassDef))]
        for call in (call for node in inside for call in _calls(node)):
            if word := _argument(call):
                yield word
            elif isinstance(call.func, ast.Name) and _about_the_parser(call, call.func.id):
                todo.append((file, call.func.id))
            elif isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and _about_the_parser(call, call.func.attr) and call.func.value.id in imported:
                todo.append((imported[call.func.value.id][0], call.func.attr))


def _about_the_parser(call: ast.Call, name: str) -> bool:
    return "parser" in name or any(isinstance(one, ast.Name) and "parser" in one.id for one in call.args)


def _imported(root: Path, file: Path, tree: ast.Module) -> dict[str, tuple[Path, str]]:
    """The names a file brings in, each with the file it comes from and its name there."""
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for one in node.names:
                found[one.asname or one.name.split(".")[-1]] = (_file(root, file, one.name), "")
        elif isinstance(node, ast.ImportFrom):
            above = "." * node.level + (node.module or "")
            for one in node.names:
                module = _file(root, file, f"{above}.{one.name}" if above.strip(".") else f"{above}{one.name}")
                found[one.asname or one.name] = (module, "") if module.is_file() else (_file(root, file, above), one.name)
    return found


def _file(root: Path, file: Path, module: str) -> Path:
    name = module.lstrip(".")
    above = len(module) - len(name)
    if above:
        return file.parents[above - 1].joinpath(*name.split(".")).with_suffix(".py")
    beside = file.parent.joinpath(*name.split(".")).with_suffix(".py")
    return beside if beside.is_file() else root.joinpath(*name.split(".")).with_suffix(".py")
