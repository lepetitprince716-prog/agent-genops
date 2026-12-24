"""Puts one table into a settings file in TOML and takes it out again. Every other character stays."""
from __future__ import annotations

import json
import re
from typing import Any

try:
    import tomllib
except ImportError:
    # Python 3.10 lacks it; its pip brings the same reader along.
    try:
        from pip._vendor import tomli as tomllib
    except ImportError:
        tomllib = None

_STRINGS = re.compile(r'"""(?:\\.|.)*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\'|#[^\n]*', re.S)
_HEADER = re.compile(r"^[ \t]*\[\[?[ \t]*([^\n\]]+?)[ \t]*\]\]?", re.M)


def read(text: str) -> dict[str, Any] | None:
    """None where nothing here can read TOML."""
    try:
        return tomllib.loads(text) if tomllib else None
    except RecursionError:
        raise ValueError("nested too deep") from None


def put(text: str, section: str, name: str, entry: dict[str, Any]) -> str:
    if tomllib is None and re.search(rf"^[ \t]*{re.escape(section)}[ \t]*=", text, re.M):
        raise ValueError(f"{section} is written inside one line")
    line = "\r\n" if "\r\n" in text else "\n"
    block = line.join([f"[{section}.{name}]", *(f"{key} = {_value(value)}" for key, value in entry.items())]) + line
    if span := _span(text, section, name):
        return text[: span[0]] + block + text[span[1] :]
    return text + ("" if not text or text.endswith("\n") else line) + (line if text.strip() else "") + block


def take_out(text: str, section: str, name: str) -> str:
    span = _span(text, section, name)
    if span is None:
        return text
    head, tail = text[: span[0]], text[span[1] :]
    return re.sub(r"(\r?\n)\r?\n$", r"\1", head) + (tail if head.strip() else tail.lstrip("\r\n"))


def _span(text: str, section: str, name: str) -> tuple[int, int] | None:
    """From our header to the last line that belongs to it, the tables below it included."""
    # Text in quotes and remarks may look like a header, so it is blanked first. Quoted names keep their place.
    def blank(found: re.Match) -> str:
        return found[0] if "\n" not in found[0] and found[0][0] != "#" else re.sub(r"[^\n]", " ", found[0])

    headers = [(m.start(), re.sub(r"[\s\"']", "", m[1])) for m in _HEADER.finditer(_STRINGS.sub(blank, text))]
    ours = f"{section}.{name}"
    first = next((n for n, (_, title) in enumerate(headers) if title == ours or title.startswith(ours + ".")), None)
    if first is None:
        return None
    after = next((at for at, title in headers[first + 1 :] if title != ours and not title.startswith(ours + ".")), len(text))
    lines = text[headers[first][0] : after].splitlines(keepends=True)
    while after < len(text) and lines and (not lines[-1].strip() or lines[-1].lstrip().startswith("#")):
        after -= len(lines.pop())
    return headers[first][0], after


def _value(value: Any) -> str:
    if isinstance(value, str):
        return f"'{value}'" if "'" not in value and value.isprintable() else json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(map(_value, value)) + "]"
    return json.dumps(value)
