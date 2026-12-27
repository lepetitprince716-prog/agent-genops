"""Whether a file lies in a folder is asked of the path, not of its letters: `/a/b2` starts with `/a/b`. A folder for a moment is cleared by ours, which can wait for a virus scanner."""
import ast
import re
from pathlib import Path

from source import calls, dotted, name, python


ALONE = {"underlight/check.py", "underlight/packs/renew.py", "underlight/hub/places.py"}  # They run without the desk, or are ours itself.


def is_path_text(node: ast.AST) -> bool:
    """`str(settings.get("page"))` is a value out of a file, not a path."""
    return isinstance(node, ast.Call) and (dotted(node.func) == "str" and bool(node.args) and isinstance(node.args[0], (ast.Name, ast.Attribute, ast.BinOp)) or isinstance(node.func, ast.Attribute) and node.func.attr in {"as_posix", "resolve", "abspath", "realpath", "normpath", "normcase"})


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path, module in python(tests=False):
        for call in calls(module):
            word = call.args[0].value if call.args and isinstance(call.args[0], ast.Constant) else "/"
            if isinstance(word, str) and re.search(r"[\\/]", word) and isinstance(call.func, ast.Attribute) and call.func.attr in {"startswith", "endswith", "removeprefix"} and call.args and (is_path_text(call.func.value) or is_path_text(call.args[0]) or isinstance(call.args[0], ast.BinOp) and is_path_text(call.args[0].left)):
                wrong.append((name(path), call.lineno, f"{call.func.attr} on the letters of a path: use is_relative_to or compare its parts"))
            called = dotted(call.func)
            if called.endswith(".mkdir") and not any(key.arg == "exist_ok" for key in call.keywords) and not any(isinstance(up, ast.Try) and call in ast.walk(up) for up in ast.walk(module)):
                wrong.append((name(path), call.lineno, "mkdir without exist_ok fails when two do it at once"))
            if name(path).startswith("underlight/") and name(path) not in ALONE and called.split(".")[-1] == "TemporaryDirectory" and "cwc" not in path.parts:
                wrong.append((name(path), call.lineno, "TemporaryDirectory fails when another program still holds a file: use hub.places.ForNow"))
    return wrong
