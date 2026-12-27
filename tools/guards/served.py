"""What the server and the page say to each other, as types for the page: `python tools/guards/served.py` writes types/served.d.ts.

The shapes come from the dataclasses and the operations themselves, so a name that changes on one side turns the check of the other red.
"""
from __future__ import annotations

import dataclasses
import json
import sys
import types
import typing
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILE = HERE / "types" / "served.d.ts"

_JSON = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "object": "Record<string, any>"}
_PLAIN = {str: "string", int: "number", float: "number", bool: "boolean", type(None): "null", Any: "any"}


def _of_schema(schema: dict[str, Any]) -> str:
    if "enum" in schema:
        return " | ".join(json.dumps(value, ensure_ascii=False) for value in schema["enum"])
    if schema.get("type") == "array":
        return f"({_of_schema(schema.get('items', {}))})[]"
    return _JSON.get(schema.get("type", ""), "any")


def _of_hint(hint: Any, known: dict[type, str]) -> str:
    if hint in known:
        return known[hint]
    if hint in _PLAIN:
        return _PLAIN[hint]
    origin, inside = typing.get_origin(hint), typing.get_args(hint)
    if origin is typing.Literal:
        return " | ".join(json.dumps(value, ensure_ascii=False) for value in inside)
    if origin in (typing.Union, types.UnionType):
        return " | ".join(_of_hint(one, known) for one in inside)
    if origin in (tuple, list):
        return f"({_of_hint(inside[0], known)})[]" if inside else "any[]"
    if origin is dict or hint is dict:
        return f"Record<string, {_of_hint(inside[1], known)}>" if inside else "Record<string, any>"
    return "any"


def _offered(door: str) -> list[str]:
    from underlight.hub import operations

    lines = []
    for operation in sorted(operations.offered(door), key=lambda one: one.name):
        given = ", ".join(f"{name}{'' if name in operation.schema['required'] else '?'}: {_of_schema(schema)}" for name, schema in operation.schema["properties"].items())
        lines.append(f"    {operation.name}: {{ {given} }}" if given else f"    {operation.name}: {{}}")
    return lines


def written() -> str:
    sys.path.insert(0, str(ROOT))
    import importlib

    from underlight.addons import finding, loading
    from underlight.hub import sheets

    for part in sorted({path.relative_to(ROOT / "underlight").parts[0] for path in (ROOT / "underlight").glob("*/**/*.py") if "\n@operation(" in path.read_text(encoding="utf-8")}):
        importlib.import_module(f"underlight.{part}")
    for addon in finding.found().values():
        loading.turn_on(addon)
    lines = ["// Written by tools/guards/served.py from the dataclasses and operations of the desk. Do not edit.", "declare namespace Served {"]
    known = {sheets.Piece: "Piece", sheets.Version: "Version", sheets.Sheet: "Sheet"}
    for shape, name in known.items():
        hints = typing.get_type_hints(shape)
        lines += [f"  interface {name} {{", *(f"    {one.name}: {_of_hint(hints[one.name], known)}" for one in dataclasses.fields(shape)), "  }"]
    lines += ["  interface Operations {", *_offered("page"), "  }", "  /** What `python cli.py` takes. The documents are held against it. */", "  interface InATerminal {", *_offered("shell"), "  }"]
    return "\n".join([*lines, "}", ""])


if __name__ == "__main__":
    FILE.write_text(written(), encoding="utf-8", newline="\n")
