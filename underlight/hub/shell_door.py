from __future__ import annotations

import hashlib
import json
import sys
from typing import Any

from . import command_line, listening, operations, places
from .client import Desk, attached, plain
from .comfy import Refused
from .mcp_door import serve
from .troubles import Trouble

SETTING_BY_SETTING = ". Give each setting as a word of its own, without JSON: --cfg 3 --mark NAME"
_KEPT = 40
AGAIN = "AFTER THAT, in the background once more:"


def main(words: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if words[:1] == ["mcp"]:
        return serve()
    if words[:1] == ["help"] and len(words) > 1:
        words = [words[1], "--help"]
    wants_help = "-h" in words or "--help" in words
    if not words or words[0] in ("-h", "--help", "help"):
        print('One step at a time: python cli.py NAME --argument value\nFor example: python cli.py make --idea "a snail that carries a house"\nEverything about one step: python cli.py help NAME\n')
        for op in operations.offered("shell"):
            print(f"{_usage(op)}\n    {op.about.splitlines()[0]}")
        return 0
    if wants_help and (op := next((op for op in operations.offered("shell") if op.name == words[0]), None)):
        print(f"{_usage(op)}\n    {op.about}")
        for name, field in op.schema["properties"].items():
            print(f"    --{name}  {_how(name, field)}{field.get('description', '')}{' One of: ' + ', '.join(field['enum']) if 'enum' in field else ''}")
        return 0
    op = next((op for op in operations.offered("shell") if op.name == words[0]), None)
    fields = op.schema["properties"] if op else {}
    given, wrong = command_line.heard(fields, _with_name(words))
    if wrong:
        print(f"expected --name value, got {wrong}{SETTING_BY_SETTING if command_line.SETTINGS in fields else ''}", file=sys.stderr)
        return 2
    desk = Desk("shell")
    desk.can_ask = sys.stdin.isatty() and sys.stdout.isatty()
    answer = desk.do(words[0], given) if words[0] != "listen" else desk.listen(given)
    if answer["ok"] and "asked" in answer["result"] and desk.can_ask:
        answer = _ask_here(desk, answer["result"])
    if answer["ok"]:
        _lay_down(desk, answer["result"])
    print(plain(answer, "shell" if words[0] != "listen" or desk.is_outside(given) else "chat"))
    if invited := listening.invitation(desk, words[0], answer):
        print(invited)
    if answer["ok"] and "ask" in answer["result"]:
        print(f"{AGAIN} {operations.typed('listen', given)}")
    return 0 if answer["ok"] else 1


def _lay_down(desk: Desk, result: dict[str, Any]) -> None:
    """A terminal shows no pictures, so what a chat would be shown becomes a file: one part, two side by side, a marked place."""
    folder = places.PACK / ".state" / "seen"
    for picture in attached(result):
        if picture.get("file") or not picture.get("path"):
            continue
        try:
            body, _ = desk.picture(picture["path"])
            file = folder / f"{hashlib.sha256(body).hexdigest()[:12]}.jpg"
            folder.mkdir(parents=True, exist_ok=True)
            file.write_bytes(body)
            picture["file"] = str(file)
        except (OSError, ValueError, Trouble, Refused) as error:
            print(f"a picture could not be fetched ({type(error).__name__})", file=sys.stderr)
    for old in sorted(folder.glob("*.jpg"), key=lambda file: file.stat().st_mtime, reverse=True)[_KEPT:]:
        old.unlink(missing_ok=True)


def _ask_here(desk: Desk, asked: dict[str, Any]) -> dict[str, Any]:
    try:
        said = input(f"{asked['for_person']} [y/N] ")
    except (EOFError, KeyboardInterrupt):
        said = ""
    desk.settle(asked["asked"], said.strip().lower() in ("y", "yes", "是", "好", "はい", "네", "예"))
    return desk.do("wait", {"id": asked["asked"]})


def _how(name: str, field: dict[str, Any]) -> str:
    if name == command_line.SETTINGS and field["type"] == "object":
        return "Not typed: each setting is a word of its own, such as --cfg 3 --mark NAME. "
    if field["type"] == "array" and field["items"]["type"] == "string":
        return "(once for each) "
    return "(JSON) " if field["type"] in ("object", "array") else ""


def _usage(op: operations.Operation) -> str:
    return f"{op.name} " + " ".join(f"--{name}" if name in op.schema["required"] else f"[--{name}]" for name in op.schema["properties"])


def _with_name(words: list[str]) -> list[str]:
    """`take circle poster --into X`: what stands before the first name belongs to the first list an operation needs."""
    first = next((name for op in operations.offered("shell") if op.name == words[0] for name in op.schema["required"] if op.schema["properties"][name]["type"] == "array"), None)
    bare = next((n for n, word in enumerate(words[1:]) if word.startswith("--")), len(words) - 1)
    return [f"--{first}", json.dumps(words[1 : bare + 1]), *words[bare + 1 :]] if first and bare else words[1:]
