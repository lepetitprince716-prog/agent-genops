"""What the tour writes down: one line of JSON for each card, choice and door. A line is only written when the visit is over, so a tour that was broken off goes on behind the last one."""
from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

FILE = "tour.jsonl"


def read(out: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    """The newest line for each visit."""
    path = out / FILE
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return {key(note): note for note in map(_whole, lines) if note}


def _whole(line: str) -> dict[str, Any] | None:
    """The last line may be cut off."""
    try:
        return json.loads(line)
    except ValueError:
        return None


def key(note: dict[str, Any]) -> tuple[str, str, str]:
    return note["card"], note["choice"], note["door"]


def write(out: Path, note: dict[str, Any]) -> None:
    path = out / FILE
    cut_off = path.is_file() and path.read_bytes()[-1:] not in (b"", b"\n")
    with path.open("a", encoding="utf-8") as file:
        file.write("\n" * cut_off + json.dumps(note, ensure_ascii=False) + "\n")


def for_cards(notes: Iterable[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """`seconds` and `smallest_card` as they stand in a `card.json`, only of what was really drawn."""
    found: dict[str, dict[str, dict[str, Any]]] = {}
    for note in notes:
        if note["door"] == "chat" and note["state"] == "done" and note.get("next") and not note.get("stood_in"):
            found.setdefault(note["draws"], {})[note["choice"]] = {"seconds": {short(note["on"]): note["next"]}, "smallest_card": note["on_gb"]}
    return found


def short(card: str) -> str:
    """A graphics card the way `card.json` names it."""
    return card.removeprefix("NVIDIA ").removeprefix("GeForce ")
