"""An operation as a line for a terminal, and back again.

Every line runs as it stands in PowerShell 5.1, cmd and bash. PowerShell 5.1 drops the double quotes inside an argument and every argument
that is empty, so no line holds either: a setting is a word of its own (`--mark NAME`), several values name their word again
(`--asked_for cfg --asked_for steps`), nothing is `--added=`, and what is deeper is written the way Python writes it, `"[{'box': [0.1, 0.2]}]"`.
Outside Windows there are only bash and its like, and a folder with a sign they would act on between double quotes stands between single ones.
"""
from __future__ import annotations

import ast
import difflib
import json
import re
import shlex
import sys
from typing import Any

SETTINGS = "settings"
_ACTED_ON = re.compile(r"""[\x00-\x1f$`%!"\u201c-\u201f]""")
"""Even between quotes."""
_BASH_ACTS_ON = re.compile(r"""[$`!"]|\\\\""")
"""Between double quotes. Between single ones it acts on nothing."""
_ALSO_INSIDE = re.compile(r"""[\x00-\x1f$`%!"'\\\x7f\u0085\u2018-\u201f\u2028\u2029]""")
_CLOSE = 0.8

Fields = dict[str, Any]


def words(fields: Fields, given: dict[str, Any]) -> list[str] | None:
    """What stands behind the name of an operation. None when a value holds a sign that a terminal would act on."""
    settings = given.get(SETTINGS)
    apart = fields.get(SETTINGS, {}).get("type") == "object" and isinstance(settings, dict) and all(_stands_alone(fields, name, value) for name, value in settings.items())
    said = []
    for name, value in given.items():
        for one, its in settings.items() if apart and name == SETTINGS else [(name, value)] if value is not None else []:
            several = its.split("\n") if isinstance(its, str) and fields.get(one, {}).get("type") == "string" else its if _are_words(its) else [its]
            for piece in several:
                if isinstance(piece, str) and _ACTED_ON.search(piece):
                    return None
                said.append(_said(one, piece if isinstance(piece, str) else str(piece).lower() if isinstance(piece, bool) else _deep(piece)))
    return said


def quoted(word: str) -> str:
    if re.fullmatch(r"[\w./:+-][\w./:=+-]*", word):
        return word
    if sys.platform != "win32" and _BASH_ACTS_ON.search(word):
        return shlex.quote(word)
    return f'"{word}{word[len(word.rstrip(chr(92))):]}"'


def heard(fields: Fields, typed: list[str]) -> tuple[dict[str, Any], str]:
    """`--name value`, `--name=value`, or a bare `--name`, which means yes. The second is the first word that is none of these."""
    pairs: list[tuple[str, str]] = []
    while typed:
        flag, typed = typed[0], typed[1:]
        if not flag.startswith("--"):
            return {}, flag
        name, equals, value = flag[2:].partition("=")
        if not equals:
            value, typed = (typed[0], typed[1:]) if typed and not typed[0].startswith("--") else ("true", typed)
        pairs.append((name.replace("-", "_"), value))
    given: dict[str, Any] = {}
    settings = {name: _loose(value) for name, value in pairs if _is_setting(fields, name)}
    for name in dict.fromkeys(name for name, _ in pairs if name not in settings):
        kind, values = fields.get(name, {}).get("type"), [value for known, value in pairs if known == name]
        if kind == "string":
            given[name] = "\n".join(values)
        elif kind in ("array", "object"):
            read = [_read(value) for value in values]
            given[name] = read[0] if len(values) == 1 else [one for value in read for one in (value if isinstance(value, list) and fields[name]["items"]["type"] == "string" else [value])] if kind == "array" else values[-1]
        else:
            given[name] = values[-1]
    if settings:
        there = given.get(SETTINGS, {})
        if not isinstance(there, dict):
            return {}, f"--{SETTINGS} {there}"
        given[SETTINGS] = {**there, **settings}
    return given, ""


def _is_setting(fields: Fields, name: str) -> bool:
    """A word the operation does not take itself is a setting, unless it looks like one of its own words spelled wrong."""
    return fields.get(SETTINGS, {}).get("type") == "object" and name not in fields and name != "version" and not difflib.get_close_matches(name, fields, n=1, cutoff=_CLOSE)


def _stands_alone(fields: Fields, name: Any, value: Any) -> bool:
    return isinstance(name, str) and re.fullmatch(r"[a-z]\w*", name) is not None and _is_setting(fields, name) and (isinstance(value, (bool, int, float)) or isinstance(value, str) and not _ACTED_ON.search(value) and _loose(value) == value)


def _are_words(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(one, str) and not _ACTED_ON.search(one) and _read(one) == one for one in value)


def _loose(value: str) -> Any:
    try:
        read = json.loads(value)
    except ValueError:
        return value
    return read if isinstance(read, (bool, int, float)) else value


def _read(value: str) -> Any:
    if value == "...":  # stands for words that are still to be written, and Python has a meaning of its own for it
        return value
    for reader in (json.loads, ast.literal_eval):
        try:
            return reader(value)
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            pass
    return value


def _said(name: str, value: str) -> str:
    return f"--{name}={quoted(value) if value else ''}" if not value or value.startswith("-") else f"--{name} {quoted(value)}"


def _deep(value: Any) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_deep(name)}: {_deep(one)}" for name, one in value.items()) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(map(_deep, value)) + "]"
    if isinstance(value, str):
        return "'" + _ALSO_INSIDE.sub(lambda sign: f"\\x{ord(sign[0]):02x}" if ord(sign[0]) < 256 else f"\\u{ord(sign[0]):04x}", value) + "'"
    return repr(value)
