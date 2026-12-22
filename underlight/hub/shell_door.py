from __future__ import annotations

import sys

from . import operations
from .client import Desk, plain
from .mcp_door import serve


def main(words: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    if words[:1] == ["mcp"]:
        return serve()
    if not words or words[0] in ("-h", "--help", "help"):
        for op in operations.offered("shell"):
            names = " ".join(f"--{n}" if n in op.schema["required"] else f"[--{n}]" for n in op.schema["properties"])
            print(f"{op.name} {names}\n    {op.about.splitlines()[0]}")
        return 0
    name, given, rest = words[0], {}, words[1:]
    while rest:
        flag = rest.pop(0)
        if not flag.startswith("--"):
            print(f"expected --name value, got {flag}", file=sys.stderr)
            return 2
        key, _, value = flag[2:].partition("=")
        given[key.replace("-", "_")] = value if "=" in flag else rest.pop(0) if rest else ""
    answer = Desk("shell").do(name, given)
    print(plain(answer))
    return 0 if answer["ok"] else 1
