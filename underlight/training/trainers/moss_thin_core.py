from __future__ import annotations

import json
import re
from pathlib import Path

from ..files import read_json, write
from . import HERE, Command, Plan, Seen

_NAME = "style"


def command(plan: Plan, place: Path, part: int, resume: str, step: int) -> Command:
    """All parts share one folder: the trainer goes on by itself from the state it finds there."""
    run, model = place / "run", Path(plan.files["model"])
    if (run / "stop").exists():
        (run / "stop").replace(run / "stop.done")
    data = plan.recipe["data"]
    prepare = ["--model_dir", str(model), "--src", str(run / "pictures"), "--cache", str(run / "prepared"), "--resolutions", data["resolutions"], "--latent_dtype", data["latent_dtype"]]
    train = [
        "--dit", str(model / "transformer"), "--cache", str(run / "prepared"), "--out", str(run / "moss"), "--name", _NAME,
        "--steps", str(plan.total), "--save_every", str(plan.save_every), "--save_state_every", str(plan.save_every), "--resume", "auto",
        *(word for name, value in plan.settings.items() for word in (f"--{name}", str(value))),
    ]
    write(run / f"part{part}" / "moss.json", json.dumps({"prepare": prepare, "train": train, "stop": str(run / "stop")}, ensure_ascii=False, indent=1))
    hidden = {"CUDA_VISIBLE_DEVICES": "-1"} if plan.device == "cpu" else {}
    return Command([plan.python, str(HERE / "run_moss.py"), str(run / f"part{part}" / "moss.json")], plan.source, {"PYTHONPATH": plan.source, "HF_HOME": str(run / "hf"), **hidden})


def seen(plan: Plan, place: Path, part: int) -> Seen:
    out = place / "run" / "moss"
    rows = _last_rows(out / "progress.jsonl")
    note = read_json(out / "run_manifest.json") or {}
    if not rows:
        return Seen()
    apart = rows[-1]["step"] - rows[0]["step"]
    pace = (rows[-1]["elapsed_s"] - rows[0]["elapsed_s"]) / apart if apart > 0 else 0
    versions = {int(found[1]): str(path) for path in out.glob(f"{_NAME}_u*.safetensors") if (found := re.search(r"_u(\d+)\.safetensors$", path.name))}
    has_state = (out / "state_latest.pt").is_file()
    stopped = (place / "run" / "stop.saved").exists()
    ended = "finished" if note.get("status") == "complete" else "stopped" if stopped else ""
    return Seen("training", rows[-1]["step"], max(0, pace), versions=tuple(sorted(versions.items())), resume="auto" if has_state else "", resume_step=note.get("step", 0) if has_state else 0, ended=ended)


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    if not (place / "run" / "moss" / "progress.jsonl").exists():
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
