"""This trainer has no way to be stopped: run_moss.py adds one. It goes on by itself from the state it finds."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from statistics import fmean
from typing import Any

from ...files import read_json, write
from .. import Plan, Seen, hearing

_LOST = 10
# Megabytes of one of its 42 blocks, and how many of them its profile for this card lets wait in main memory.
_BLOCK, _OUT, _OUT_LOKR = 216, 32, 38


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    """Every start writes into the same file, and what the one before left there would count as steps while this one still loads."""
    if plan.here and (rows := Path(plan.here) / "progress.jsonl").is_file():
        rows.replace(rows.with_name(f"progress-before-part{plan.part}.jsonl"))
    return files


def leaves_out(plan: Plan) -> list[str]:
    """Its LoKr always has the full rank, whatever number it is given."""
    now = plan.values
    return ["rank", *(["alpha"] if now.get("alpha") != now.get("rank") else [])] if now.get("network") == "lokr" else []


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
    # A step without a number is thrown away in silence and the next one tried, up to an end that looks well. So many in a row do not come back.
    lost = len(rows) >= _LOST and all(row["grad_norm"] is None for row in rows[-_LOST:])
    return replace(
        hearing.hear(plan, place, part), phase="training", step=rows[-1]["step"], seconds_per_step=max(0, pace), loss=fmean([row["loss"] for row in rows if row["loss"] is not None] or [0]),
        resume="auto" if has_state else "", resume_step=note.get("step", 0) if has_state else 0, ended=ended, error="not a number" if lost else "",
    )


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    if not (place / "run" / "all" / "progress.jsonl").exists():
        return False
    write(place / "run" / "stop", "")
    return True


def put_there(plan: Plan) -> float:
    now = plan.values
    blocks = now.get("blocks_out", _OUT_LOKR if now.get("network") == "lokr" else _OUT)
    return blocks * _BLOCK / (2 if now.get("squeeze") == "fp8" else 1)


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
    return rows
