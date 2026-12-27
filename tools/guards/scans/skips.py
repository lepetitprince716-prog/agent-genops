"""A test that is left out while one of our own files is not there goes quiet for ever once the file has moved. So the file it waits for has to be there today."""
import ast
from pathlib import Path

from source import ROOT, calls, dotted, name, python

ASKS = {"exists", "is_dir", "is_file"}
SAID = "the test goes quiet when a file is not there, and "


def words(node: ast.AST, module: ast.Module) -> list[str]:
    """The names in `PACK / "desk" / "page"`, also behind a constant of this file."""
    if isinstance(node, ast.Name):
        node = next((one.value for one in module.body if isinstance(one, ast.Assign) and dotted(one.targets[0]) == node.id), node)
    return [one.value for one in sorted((one for one in ast.walk(node) if isinstance(one, ast.Constant) and isinstance(one.value, str)), key=lambda one: (one.lineno, one.col_offset))]


def asked(test: ast.AST, module: ast.Module, path: Path) -> str:
    """What is wrong with waiting for this file."""
    for call in calls(test):
        if not isinstance(call.func, ast.Attribute) or call.func.attr not in ASKS or dotted(call.func).startswith("os."):
            continue
        way = words(call.func.value, module)
        if way == ["piece.json"]:
            continue
        if not way:
            return "this check cannot see which: write its path here"
        if not any((up / "/".join(way)).exists() for up in (ROOT / "underlight", *path.parents)):
            return f"{'/'.join(way)} is not there"
    return ""


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path, module in python(tests=True):
        for call in calls(module):
            if dotted(call.func).split(".")[-1] in {"skipUnless", "skipIf"} and call.args and (why := asked(call.args[0], module, path)):
                wrong.append((name(path), call.lineno, SAID + why))
        for one in ast.walk(module):
            if isinstance(one, ast.If) and any(dotted(call.func).endswith(("skipTest", "SkipTest")) for part in one.body for call in calls(part)) and (why := asked(one.test, module, path)):
                wrong.append((name(path), one.lineno, SAID + why))
    return wrong
