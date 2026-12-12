# SPDX-License-Identifier: Apache-2.0
"""Uniform command output: findings, then NEXT lines a reader can follow literally."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

MARKS = {"ok": "OK  ", "info": "    ", "warn": "WARN", "fail": "FAIL"}

EXIT_OK = 0
EXIT_PROBLEM = 1
EXIT_USAGE = 2
EXIT_HOLD = 3

_PLAIN = re.compile(r"[\w./:=@%+-]+")
# A bare word starts with a letter, digit, _, . or /, or is an option name or a negative number. PowerShell
# reads a leading @ as splatting, a comma as an array and -name.ext as two arguments; zsh expands a leading
# =, and with MAGIC_EQUAL_SUBST also = after = or :.
_BARE_START = re.compile(r"[\w./]|--?[A-Za-z0-9_][A-Za-z0-9_-]*$|-[0-9]+\.[0-9]+$")
_ZSH_EQUALS = re.compile(r"[=:]=")
# Inside double quotes bash and zsh still expand $ and backticks, act on \ and on ! (history), and
# PowerShell expands $ and backticks and ends the string at a typographic double quote too.
_NOT_IN_DOUBLE = re.compile(r'[$`"!\n\r\u201c\u201d\u201e]|\\\\|\\$')
# PowerShell ends a single-quoted string at any of these.
_SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"


def shell_quote(text: str, windows: bool | None = None) -> str:
    """Quote one argument so that bash, zsh and PowerShell pass it on unchanged.

    Plain words stay bare. Text that no shell changes inside double quotes goes in double quotes. The
    rest goes in single quotes, where nothing expands: PowerShell style on Windows, POSIX style elsewhere.
    Run in the other family of shells, either style may change the words but runs nothing.
    """
    text = str(text)
    if _PLAIN.fullmatch(text) and _BARE_START.match(text) and not _ZSH_EQUALS.search(text):
        return text
    if not _NOT_IN_DOUBLE.search(text):
        return '"' + text + '"'
    if os.name == "nt" if windows is None else windows:
        return "'" + "".join(c * 2 if c in _SINGLE_QUOTES else c for c in text) + "'"
    return "'" + "".join(f"'\"{c}\"'" if c in _SINGLE_QUOTES else c for c in text) + "'"


@dataclass
class Report:
    title: str
    lines: list[tuple[str, str]] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    code: int | None = None
    prog: str = "comfy.py"

    def cmd(self, rest: str) -> str:
        return f"{self.prog} {rest}"

    def ok(self, text: str) -> None:
        self.lines.append(("ok", text))

    def info(self, text: str) -> None:
        self.lines.append(("info", text))

    def warn(self, text: str) -> None:
        self.lines.append(("warn", text))

    def fail(self, text: str) -> None:
        self.lines.append(("fail", text))

    def next(self, text: str) -> None:
        if text not in self.next_steps:
            self.next_steps.append(text)

    @property
    def exit_code(self) -> int:
        if self.code is not None:
            return self.code
        return EXIT_PROBLEM if any(level == "fail" for level, _ in self.lines) else EXIT_OK

    def render(self, as_json: bool = False) -> str:
        if as_json:
            return json.dumps(
                {
                    "title": self.title,
                    "exit_code": self.exit_code,
                    "findings": [{"level": lvl, "text": txt} for lvl, txt in self.lines],
                    "next": self.next_steps,
                    "data": self.data,
                },
                indent=2,
                ensure_ascii=False,
                default=str,
            )
        out = [f"== {self.title}"]
        out.extend(f"{MARKS[lvl]} {txt}" for lvl, txt in self.lines)
        out.extend(f"NEXT: {step}" for step in self.next_steps)
        return "\n".join(out)
