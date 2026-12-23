from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from ..files import read_json, write, write_json
from . import Command, Plan, Seen

_NAME = "style"


def command(plan: Plan, place: Path, part: int, resume: str, step: int) -> Command:
    here = _here(place, part)
    recipe = plan.recipe
    data = {
        "general": {"caption_extension": ".txt"},
        "datasets": {"resolution": plan.resolution, "batch_size": recipe["together"], "enable_bucket": True, **recipe["data"]},
        "subsets": {"image_dir": _slashed(place / "run" / "pictures"), "num_repeats": 1},
    }
    write(here / "data.toml", "\n".join([_lines("[general]", data["general"]), _lines("[[datasets]]", data["datasets"]), _lines("[[datasets.subsets]]", data["subsets"])]))
    workers = {"max_data_loader_n_workers": 0} if os.name == "nt" else {"max_data_loader_n_workers": 2, "persistent_data_loader_workers": True}
    settings: dict[str, Any] = {
        **{key: _slashed(path) for key, path in plan.files.items()},
        **plan.settings,
        **workers,
        "dataset_config": _slashed(here / "data.toml"),
        "tokenizer_cache_dir": _slashed(Path(plan.source).parent / "tokenizers"),
        "output_dir": _slashed(here),
        "output_name": _NAME,
        "save_model_as": "safetensors",
        "max_train_steps": plan.total,
        "save_every_n_steps": plan.save_every,
        "save_state": True,
        "save_last_n_steps_state": 1,
        "gradient_accumulation_steps": recipe["gather"],
        "cache_latents": True,
        "cache_text_encoder_outputs": True,
        "no_metadata": True,
        "metadata_title": plan.title,
        "run_control": True,
        "console_log_simple": True,
    }
    if plan.shows:
        write_json(here / "shows.json", plan.shows)
        settings |= {"sample_prompts": _slashed(here / "shows.json"), "sample_every_n_steps": plan.save_every, "sample_at_first": not resume}
    if plan.device == "cpu":
        settings["optimizer_type"] = "AdamW"
    if resume:
        # Without the second line it starts counting at 0 and trains the whole length once more.
        settings |= {"resume": _slashed(Path(resume)), "skip_until_initial_step": True}
    write(here / "settings.toml", _lines("", settings))
    program = "trainer.py" if plan.practice else recipe["program"]
    hidden = {"CUDA_VISIBLE_DEVICES": "-1"} if plan.device == "cpu" else {}
    return Command([plan.python, program, "--config_file", _slashed(here / "settings.toml")], plan.source, {"HF_HOME": str(place / "run" / "hf"), **hidden})


def seen(plan: Plan, place: Path, part: int) -> Seen:
    here = _here(place, part)
    status = read_json(here / f"{_NAME}_run" / "status.json")
    if not status:
        return Seen()
    versions = {}
    for event in _events(here / f"{_NAME}_run" / "events.jsonl"):
        path = Path(event.get("path") or "")
        # The last one is written twice, the second time without its step in the name.
        if event["event"] == "checkpoint_saved" and "-step" in path.name and path.is_file():
            versions[event["step"]] = str(path)
    kept = status["last_state"] or {}
    resume = kept.get("path", "") if (Path(kept.get("path") or "-") / "train_state.json").is_file() else ""
    ended = {"finished": "finished", "stopped": "stopped", "failed": "failed", "interrupted": "stopped", "aborted": "failed"}.get(status["state"], "")
    return Seen(
        phase="starting" if status["state"] == "starting" else "training",
        step=status["progress"]["global_step"],
        seconds_per_step=status["speed"]["sec_per_step"] or 0,
        loss=status["loss"]["average"] or 0,
        versions=tuple(sorted(versions.items())),
        samples=tuple(sorted((int(found[1]), str(path)) for path in (here / "sample").glob("*.png") if (found := re.match(rf"{_NAME}_(\d+)_", path.name)))),
        resume=resume,
        resume_step=kept.get("step", 0) if resume else 0,
        ended=ended,
        error=str(status["error"] or ""),
    )


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    run = _here(place, part) / f"{_NAME}_run"
    status = read_json(run / "status.json")
    # What is sent before the first step is thrown away by the trainer.
    if not status or status["state"] not in ("running", "paused") or status["progress"]["global_step"] < 1:
        return False
    write_json(run / "commands" / f"{time.time_ns()}_stop.json", {"command": "stop", "save": True, "save_state": True})
    return True


def _here(place: Path, part: int) -> Path:
    return place / "run" / f"part{part}"


def _events(path: Path) -> list[dict[str, Any]]:
    found = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return found
    for line in lines:
        try:
            found.append(json.loads(line))
        except ValueError:
            pass
    return found


def _slashed(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def _lines(head: str, values: dict[str, Any]) -> str:
    """JSON writes strings, numbers, lists and true/false the way TOML reads them."""
    return "\n".join(filter(None, [head, *(f"{name} = {json.dumps(value, ensure_ascii=False)}" for name, value in values.items())])) + "\n"
