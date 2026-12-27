"""A row of things in a sentence is joined as the reader's language does it, not with a Latin comma."""
import ast
import re
from pathlib import Path

from source import calls, dotted, files, name, python


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path, module in python(tests=False):
        if not name(path).startswith(("underlight/", "addons/")) or "cwc" in path.parts:
            continue
        for call in calls(module):
            if dotted(call.func).split(".")[-1] not in {"say", "Trouble", "Fact"}:
                continue
            for key in call.keywords:
                for inner in calls(key.value):
                    if isinstance(inner.func, ast.Attribute) and inner.func.attr == "join" and isinstance(inner.func.value, ast.Constant) and inner.func.value.value == ", ":
                        wrong.append((name(path), inner.lineno, f"`{key.arg}` goes into a sentence of any language with a Latin comma: give it as a list"))
    for path in files("underlight/desk/**/*.js", "underlight/editor/*.js", "addons/**/*.js"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bsay\((?:[^()]|\([^()]*\))*\.join\(', '\)", line):
                wrong.append((name(path), number, "a row of things goes into a sentence with a Latin comma: give `say` the list"))
    return wrong
