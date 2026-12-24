"""Puts one entry into a settings file in JSON, comments allowed, and takes it out again. Every other character stays."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..hub import parsing

_BLANK = re.compile(r"(?:[ \t\r\n]+|//[^\n]*|/\*.*?\*/)*", re.S)
_REST_OF_LINE = re.compile(r"[ \t]*(?:/\*[^\n]*?\*/[ \t]*)*(?://[^\r\n]*)?(?=\r?\n|$)")
_LINE_BREAK = re.compile(r"(?:\r?\n)?[ \t]*\Z")
_PLAIN = re.compile(r"[^\s,\]}/]+")


@dataclass(frozen=True)
class _Member:
    name: str
    start: int
    value: _Part


@dataclass(frozen=True)
class _Part:
    start: int
    end: int
    read: Any
    members: list[_Member] = field(default_factory=list)


def read(text: str) -> dict[str, Any]:
    return _document(text).read if text.strip() else {}


def put(text: str, section: str, name: str, entry: dict[str, Any]) -> str:
    if not text.strip():
        return json.dumps({section: {name: entry}}, indent=2, ensure_ascii=False) + "\n"
    root = _document(text)
    held = _member(root, section)
    if held is None:
        return _add(text, root, section, {name: entry})
    if not isinstance(held.value.read, dict):
        raise ValueError(f"{section} is not a list of names")
    known = _member(held.value, name)
    if known is None:
        return _add(text, held.value, name, entry)
    return text[: known.value.start] + _written(text, entry, _indent_at(text, known.start), known.value) + text[known.value.end :]


def take_out(text: str, section: str, name: str) -> str:
    held = _member(_document(text), section) if text.strip() else None
    known = _member(held.value, name) if held else None
    if known is None:
        return text
    among = held.value.members
    at = among.index(known)
    start = among[at - 1].value.end if at else held.value.start + 1
    ahead, behind, closing = text[start : known.start], text[known.value.end : held.value.end - 1], text[held.value.end - 1 :]
    if _comma(behind, 0) >= 0:
        behind = _without_comma(behind)
    elif at:
        ahead = _without_comma(ahead)
    if len(among) == 1 and not (ahead + behind).strip():
        return text[:start] + closing
    # What stood behind our entry must not end up in a remark that stands in front of it.
    if "//" not in ahead or _REST_OF_LINE.match(behind + closing):
        ahead = _LINE_BREAK.sub("", ahead)
    return text[:start] + ahead + behind + closing


def _add(text: str, into: _Part, name: str, value: Any) -> str:
    many_lines = "\n" in text[into.start : into.end] or (not into.members and "\n" in text)
    if not many_lines:
        entry = f"{json.dumps(name)}: {json.dumps(value, ensure_ascii=False)}"
        at = into.members[-1].value.end if into.members else into.start + 1
        comma = _comma(text, at) if into.members else -1
        if comma >= 0:
            return text[: comma + 1] + " " + entry + text[comma + 1 :]
        return text[:at] + (", " if into.members else "") + entry + text[at:]
    line = "\r\n" if "\r\n" in text else "\n"
    outside = _indent_at(text, into.start)
    inside = _indent_at(text, into.members[-1].start) if into.members else outside + _step(text)
    entry = line + inside + f"{json.dumps(name)}: " + _written(text, value, inside)
    if not into.members:
        remarks = text[into.start + 1 : into.end - 1].rstrip()
        return text[: into.start + 1] + entry + remarks + line + outside + text[into.end - 1 :]
    last = into.members[-1].value.end
    comma = _comma(text, last)
    at = _line_over(text, last if comma < 0 else comma + 1)
    return text[:last] + ("," if comma < 0 else "") + text[last:at] + entry + ("," if comma >= 0 else "") + text[at:]


def _written(text: str, value: Any, indent: str, instead: _Part | None = None) -> str:
    if instead and "\n" not in text[instead.start : instead.end]:
        return json.dumps(value, ensure_ascii=False)
    line = "\r\n" if "\r\n" in text else "\n"
    return json.dumps(value, indent=_step(text), ensure_ascii=False).replace("\n", line + indent)


def _member(part: _Part, name: str) -> _Member | None:
    return next((m for m in reversed(part.members) if m.name == name), None)


def _step(text: str) -> str:
    found = re.search(r"\n([ \t]+)\S", text)
    return found[1] if found else "  "


def _indent_at(text: str, at: int) -> str:
    return re.match(r"[ \t]*", text[text.rfind("\n", 0, at) + 1 :])[0]


def _comma(text: str, at: int) -> int:
    at = _BLANK.match(text, at).end()
    return at if text[at : at + 1] == "," else -1


def _without_comma(between: str) -> str:
    comma = _comma(between, 0)
    return between[:comma] + between[comma + 1 :]


def _line_over(text: str, at: int) -> int:
    """The end of the line when only a remark follows, so that the remark stays with what it is about."""
    found = _REST_OF_LINE.match(text, at)
    return found.end() if found else at


def _document(text: str) -> _Part:
    at = _BLANK.match(text).end()
    part = _part(text, at)
    if not isinstance(part.read, dict) or _BLANK.match(text, part.end).end() != len(text):
        raise ValueError("not one JSON object")
    return part


def _part(text: str, start: int, deep: int = 0) -> _Part:
    if deep > parsing.DEEPEST:
        raise ValueError(f"nested too deep at {start}")
    opening = text[start : start + 1]
    if opening not in ("{", "["):
        found = json.decoder.scanstring(text, start + 1) if opening == '"' else None
        if found:
            return _Part(start, found[1], found[0])
        plain = _PLAIN.match(text, start)
        if not plain:
            raise ValueError(f"a value is missing at {start}")
        return _Part(start, plain.end(), json.loads(plain[0]))
    closing = "}" if opening == "{" else "]"
    members, items, at = [], [], start + 1
    while True:
        at = _BLANK.match(text, at).end()
        if text[at : at + 1] == closing:
            read = {m.name: m.value.read for m in members} if opening == "{" else items
            return _Part(start, at + 1, read, members)
        if opening == "{":
            if text[at : at + 1] != '"':
                raise ValueError(f"a name is missing at {at}")
            name, end = json.decoder.scanstring(text, at + 1)
            colon = _BLANK.match(text, end).end()
            if text[colon : colon + 1] != ":":
                raise ValueError(f"a colon is missing at {colon}")
            value = _part(text, _BLANK.match(text, colon + 1).end(), deep + 1)
            members.append(_Member(name, at, value))
        else:
            value = _part(text, at, deep + 1)
            items.append(value.read)
        at = _BLANK.match(text, value.end).end()
        if text[at : at + 1] == ",":
            at += 1
        elif text[at : at + 1] != closing:
            raise ValueError(f"a comma is missing at {at}")
