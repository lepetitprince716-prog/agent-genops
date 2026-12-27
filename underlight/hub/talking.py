"""An AI program at the chat door, for whoever tries it out: it starts the door as a chat program does and talks to it line by line."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Iterator
from typing import Any

from .places import PACK

_STEP = re.compile(r"^(NEXT|REPAIR): (\w+)\(", re.M)
_NAME = re.compile(r"\s*,?\s*(\w+)=")


class DoorClosed(RuntimeError):
    """The chat door ended in the middle of a call."""


class Chat:
    def __init__(self, version: str = "2025-11-25", name: str = "walk") -> None:
        self.program = subprocess.Popen(
            [sys.executable, "-B", str(PACK / "cli.py"), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        self.count = 0
        self.hello = self.ask("initialize", protocolVersion=version, capabilities={}, clientInfo={"name": name, "version": "1"})
        self.send(method="notifications/initialized")

    def send(self, **message: Any) -> None:
        self.program.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        self.program.stdin.flush()

    def ask(self, method: str, **params: Any) -> dict[str, Any]:
        self.count += 1
        try:
            self.send(id=self.count, method=method, params=params)
            for line in self.program.stdout:
                answer = json.loads(line)
                if answer.get("id") == self.count and "method" not in answer:
                    return answer["result"]
        except OSError:
            pass
        raise DoorClosed(method)

    def call(self, name: str, **given: Any) -> dict[str, Any]:
        return self.ask("tools/call", name=name, arguments=given)

    def use(self, name: str, **given: Any) -> list[dict[str, Any]]:
        return self.call(name, **given)["content"]

    def close(self) -> int:
        self.program.stdin.close()
        return self.program.wait(10)


def facts(text: str) -> dict[str, str]:
    return dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)


def following(text: str) -> tuple[str, dict[str, Any]]:
    """The step an answer names behind NEXT, and what it already holds. Nothing when it names none."""
    return next(((do, given) for kind, do, given in _steps(text) if kind == "NEXT"), ("", {}))


def trouble(text: str) -> dict[str, Any]:
    """What an answer that is a mistake says: its code, its words and the ways out."""
    code, _, said = text.splitlines()[0].partition(": ")
    return {"code": code, "say": said, "repairs": [{"do": do, "with": given} for kind, do, given in _steps(text) if kind == "REPAIR"]}


def _steps(text: str) -> Iterator[tuple[str, str, dict[str, Any]]]:
    read = json.JSONDecoder().raw_decode
    for found in _STEP.finditer(text):
        kind, do, given, at = found[1], found[2], {}, found.end()
        while name := _NAME.match(text, at):
            given[name[1]], at = read(text, name.end())
        yield (kind, given["what"], given.get("with", {})) if do in ("do_more", "read_more") else (kind, do, given)
