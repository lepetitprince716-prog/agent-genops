# SPDX-License-Identifier: Apache-2.0
"""Uniform command output: findings, then NEXT lines a reader can follow literally."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

MARKS = {"ok": "OK  ", "info": "    ", "warn": "WARN", "fail": "FAIL"}

EXIT_OK = 0
EXIT_PROBLEM = 1
EXIT_USAGE = 2
EXIT_HOLD = 3

_PLAIN = re.compile(r"[\w./:=@%+,-]+")


def shell_quote(text: str) -> str:
    """Quote for bash, zsh, PowerShell and cmd alike: plain words stay bare, the rest go in double quotes."""
    text = str(text)
    if _PLAIN.fullmatch(text):
        return text
    return '"' + text.replace('"', '\\"') + '"'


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
