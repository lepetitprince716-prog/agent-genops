"""This trainer has no way to be stopped: run_moss.py adds one. It goes on by itself from the state it finds."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from ...files import read_json, write
from .. import Plan, Seen, hearing


def seen(plan: Plan, place: Path, part: int) -> Seen:
    out = place / "run" / "all"
    rows = _last_rows(out / "progress.jsonl")
    note = read_json(out / "run_manifest.json") or {}
    if not rows:
        return Seen()
    apart = rows[-1]["step"] - rows[0]["step"]
    pace = (rows[-1]["elapsed_s"] - rows[0]["elapsed_s"]) / apart if apart > 0 else 0
    has_state = (out / "state_latest.pt").is_file()
    stopped = (place / "run" / "stop.saved").exists()
    ended = "finished" if note.get("status") == "complete" else "stopped" if stopped else ""
    return replace(hearing.hear(plan, place, part), phase="training", step=rows[-1]["step"], seconds_per_step=max(0, pace), resume="auto" if has_state else "", resume_step=note.get("step", 0) if has_state else 0, ended=ended)


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    if not (place / "run" / "all" / "progress.jsonl").exists():
        return False
    write(place / "run" / "stop", "")
    return True


def _last_rows(path: Path, count: int = 40) -> list[dict]:
    try:
        with open(path, "rb") as file:
            file.seek(0, 2)
            file.seek(max(0, file.tell() - count * 700))
            lines = file.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    # The clock starts again with every part.
    for place in range(len(rows) - 1, 0, -1):
        if rows[place]["elapsed_s"] < rows[place - 1]["elapsed_s"]:
            return rows[place:]
    return rows
