# SPDX-License-Identifier: Apache-2.0
"""Match ComfyUI and PyTorch error text against a table of known causes and fixes."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .models import closest, combo_options

DATA = Path(__file__).resolve().parents[2] / "data" / "errors.json"

# Lines that start or carry an error in a ComfyUI console log.
LOG_ERROR_RE = re.compile(
    r"(error|exception|traceback|failed|not found|out of memory|cannot|could not|invalid|"
    r"mismatch|nan|unauthorized|refused|IMPORT FAILED)",
    re.IGNORECASE,
)


@dataclass
class Match:
    entry: dict
    matched: str


@lru_cache(maxsize=1)
def _table() -> list[dict]:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    entries = data["errors"]
    for entry in entries:
        entry["_compiled"] = [re.compile(p, re.IGNORECASE) for p in entry["match"]]
    return entries


def match(text: str, limit: int = 3) -> list[Match]:
    hits: list[Match] = []
    for entry in _table():
        for pattern in entry["_compiled"]:
            found = pattern.search(text)
            if found:
                hits.append(Match(entry, found.group(0)))
                break
        if len(hits) >= limit:
            break
    return hits


def error_text_from_history(item: dict) -> str | None:
    """Pull the exception out of a /history entry, if the run failed."""
    status = item.get("status") or {}
    for message in status.get("messages") or []:
        if isinstance(message, list) and len(message) == 2 and message[0] == "execution_error":
            info = message[1] or {}
            lines = [
                f"node #{info.get('node_id')} {info.get('node_type')}: "
                f"{info.get('exception_type')}: {info.get('exception_message')}"
            ]
            tail = info.get("traceback") or []
            lines.extend(str(x).rstrip() for x in tail[-6:])
            return "\n".join(lines)
    return None


def error_text_from_log(text: str, max_lines: int = 60) -> str:
    """Keep the last error-looking region of a console log."""
    lines = text.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        if LOG_ERROR_RE.search(lines[i]):
            start = max(0, i - max_lines + 10)
            return "\n".join(lines[start:i + 10])
    return "\n".join(lines[-max_lines:])


def allowed(options: list[str], limit: int = 15) -> str:
    shown = ", ".join(options[:limit])
    return shown + (f" ... ({len(options)} in all)" if len(options) > limit else "")


def validation_lines(body: Any) -> tuple[list[str], list[str]]:
    """Readable lines from a 400 answer of POST /prompt, and NODE.INPUT=VALUE fixes for file names with a close match."""
    if not isinstance(body, dict):
        return [str(body)[:500]], []
    lines: list[str] = []
    fixes: list[str] = []
    err = body.get("error") or {}
    if isinstance(err, dict) and err.get("message"):
        detail = f" ({err.get('details')})" if err.get("details") else ""
        lines.append(f"{err.get('message')}{detail}")
    for node_id, node_err in (body.get("node_errors") or {}).items():
        kind = node_err.get("class_type", "?")
        for item in node_err.get("errors") or []:
            line = f"node #{node_id} {kind}: {item.get('message')}"
            if item.get("details"):
                line += f" - {item.get('details')}"
            extra = item.get("extra_info") or {}
            options = combo_options(extra.get("input_config"))
            received = extra.get("received_value")
            if options and isinstance(received, str):
                near = closest(options, received)
                if near:
                    line += f" | closest available: {', '.join(near)}"
                    fixes.append(f"{node_id}.{extra.get('input_name')}={near[0]}")
                else:
                    line += f" | allowed: {allowed(options)}"
            lines.append(line)
    return (lines or [json.dumps(body)[:500]]), fixes

