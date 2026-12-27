"""Input limits and the one JSON reader every ingest path uses.

The limits keep a hostile or broken file from exhausting memory or the stack. They are
far above any real workflow: large production canvases have a few hundred nodes and are
a few megabytes.
"""

from __future__ import annotations

import json
import math
import os
from itertools import accumulate
from pathlib import Path
from typing import Any

from ..report import Code, CwcError, ExitCode, Finding, Severity

MAX_JSON_BYTES = 64 * 1024 * 1024  # a JSON document, or the text of one PNG chunk
MAX_PNG_BYTES = 256 * 1024 * 1024  # a whole PNG file, image data included
# Nesting of JSON objects and arrays. The deepest real documents are node definitions, 26 levels
# in all; each nested dynamic combo adds 6, so 64 leaves room for about nine of them.
MAX_DEPTH = 64
MAX_NODES = 5000  # canvas nodes, or authoring entries
MAX_LINKS = 20000  # canvas link tuples
# Node, link and slot ids are small integers or digit strings. Past 4300 digits ``int()`` raises
# on a string, and every consumer reads ids as plain integers, so the limit is far below that.
MAX_ID_DIGITS = 32
# Canvas coordinates and sizes; real canvases stay within a few thousand units. Two coordinates of
# this size cannot overflow a width, where two near 1e308 could.
MAX_COORDINATE = 1e9
MAX_REPORTED = 20  # shape problems listed before the rest are summarised


def input_error(code: Code, message: str, *, hint: str = "", nodes: tuple[str, ...] = ()) -> CwcError:
    return input_errors([Finding(code, Severity.ERROR, message, nodes=nodes, hint=hint)])


def input_errors(findings: list[Finding]) -> CwcError:
    return CwcError(ExitCode.INPUT_ERROR, findings)


def read_file(path: str | os.PathLike[str], what: str) -> bytes:
    """The bytes of an input file; one larger than any input may be is refused.

    The size is checked first, so a large regular file is refused unread. The read itself is
    bounded too, because ``st_size`` says nothing for a pipe or a device (it is 0) and a file
    can grow after the check: it stops one byte past the limit.
    """
    file = Path(path)
    try:
        size = file.stat().st_size
        if size > MAX_PNG_BYTES:
            raise input_error(Code.I3, f"{what} {file} is {size} bytes; the limit is {MAX_PNG_BYTES}")
        with file.open("rb") as handle:
            data = handle.read(MAX_PNG_BYTES + 1)
    except OSError as exc:
        raise input_error(Code.I1, f"cannot read {what} {file}: {exc.strerror or exc}") from None
    if len(data) > MAX_PNG_BYTES:
        raise input_error(Code.I3, f"{what} {file} runs past the limit of {MAX_PNG_BYTES} bytes")
    return data


def is_finite(value: int | float) -> bool:
    """``math.isfinite`` for a JSON number: an integer is finite, however many digits it has.

    ``math.isfinite`` converts to a float first and raises ``OverflowError`` for an integer of
    more than about 308 digits, which JSON accepts.
    """
    return not isinstance(value, float) or math.isfinite(value)


def is_id_int(value: int) -> bool:
    """Whether an integer id has at most ``MAX_ID_DIGITS`` digits."""
    return abs(value) < 10**MAX_ID_DIGITS


def parse_json(data: bytes, what: str) -> Any:
    """Decode UTF-8 JSON (a leading BOM is allowed) within the size and depth limits.

    Rejects what ``JSON.parse`` rejects but Python accepts: ``NaN`` and ``Infinity``.
    """
    if len(data) > MAX_JSON_BYTES:
        raise input_error(Code.I3, f"{what} is {len(data)} bytes; the limit is {MAX_JSON_BYTES}")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise input_error(Code.I1, f"{what} is not UTF-8 text: {exc.reason} at byte {exc.start}") from None
    if exceeds_depth(text):
        raise input_error(Code.I3, f"{what} nests deeper than the limit of {MAX_DEPTH} levels")
    try:
        return json.loads(text, parse_constant=reject_constant)
    except ValueError as exc:
        raise input_error(Code.I1, f"{what} is not valid JSON: {exc}") from None


_WINDOW = 1 << 20  # characters scanned at a time, so the scan's own memory stays small
_SHAPES = bytes.maketrans(b"{}", b"[]")
_REST = bytes(set(range(256)) - set(b'"[]{}'))
_STEP = {ord("["): 1, ord("]"): -1}


def exceeds_depth(text: str) -> bool:
    """Whether ``text`` opens more than ``MAX_DEPTH`` arrays and objects at once.

    Every reader of external JSON asks this before it parses, so the parser never sees a deeper
    document: its C scanner recurses once per level and, on some Python versions and systems,
    runs off the end of the C stack instead of raising ``RecursionError``. The count ignores
    whether the document is valid JSON (that is the parser's to report) and counts every
    bracket outside a string.

    The scan is linear and runs in C. Escaped backslashes and escaped quotes are cut out (of a
    run of backslashes the odd one is left, and that is the one that escapes), so every
    remaining quote opens or closes a string. Then only quotes and brackets are kept. Two quotes
    side by side change nothing for what follows and go; what still stands between two quotes is
    inside a string and goes too. Taking out every innermost pair of brackets lowers a balanced
    document by one level, so one that is empty after ``MAX_DEPTH`` rounds is within the limit.
    Only the others are counted bracket by bracket.
    """
    plain = text.replace("\\\\", "").replace('\\"', "")
    windows = (plain[start : start + _WINDOW] for start in range(0, len(plain), _WINDOW))
    marks = b"".join(window.encode("utf-8", "surrogatepass").translate(_SHAPES, _REST) for window in windows)
    marks = marks.replace(b'""', b"")
    if b'"' in marks:
        marks = b"".join(marks.split(b'"')[::2])
    left, before = marks, -1
    for _ in range(MAX_DEPTH):
        if len(left) in (0, before):
            break
        before = len(left)
        left = left.replace(b"[]", b"")
    return bool(left) and max(accumulate(map(_STEP.__getitem__, marks))) > MAX_DEPTH


def reject_constant(name: str) -> Any:
    """``json.loads`` ``parse_constant`` hook: ``NaN`` and ``Infinity`` are not JSON."""
    raise ValueError(f"{name} is not allowed in JSON")
