"""What data cannot say of sd-scripts. From 0.13.0 on it keeps files on how it stands and takes orders; before that its log has to do."""
from __future__ import annotations

import math
import os
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from ...files import read_json, write_json
from .. import Plan, Seen, hearing

_ENDED = {"finished": "finished", "stopped": "stopped", "failed": "failed", "interrupted": "stopped", "aborted": "failed"}


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    settings = files["settings.toml"]
    settings |= {"max_data_loader_n_workers": 0} if os.name == "nt" else {"max_data_loader_n_workers": 2, "persistent_data_loader_workers": True}
    if settings.get("lr_scheduler") == "constant" and settings.get("lr_warmup_steps"):
        settings["lr_scheduler"] = "constant_with_warmup"
    # Ours has the tokenizers beside it. Any other finds them where it put them itself.
    tokenizers = Path(plan.source).parent / "tokenizers"
    if plan.ours:
        settings["tokenizer_cache_dir"] = str(tokenizers).replace("\\", "/")
    else:
        settings.pop("tokenizer_cache_dir")
    if plan.shows:
        write_json(Path(plan.here) / "shows.json", plan.shows)
        settings |= {"sample_prompts": f"{plan.here}/shows.json".replace("\\", "/"), "sample_every_n_steps": plan.save_every, "sample_at_first": not plan.resume}
    return files


def _run(place: Path, part: int) -> Path:
    return place / "run" / f"part{part}" / "style_run"


def seen(plan: Plan, place: Path, part: int) -> Seen:
    heard = hearing.hear(plan, place, part)
    status = read_json(_run(place, part) / "status.json")
    if not status:
        return heard
    begins = hearing.begun(place, part)
    kept = status["last_state"] or {}
    resume = kept.get("path", "") if (Path(kept.get("path") or "-") / "train_state.json").is_file() else ""
    return replace(
        heard,
        phase="starting" if status["state"] == "starting" and not heard.step else "training",
        # Its files are written every few seconds, its bar at every step.
        step=min(max(heard.step, begins + status["progress"]["global_step"]), plan.total),
        seconds_per_step=status["speed"]["sec_per_step"] or heard.seconds_per_step,
        loss=loss if (loss := status["loss"]["average"]) and math.isfinite(loss) else heard.loss,
        resume=resume, resume_step=begins + kept.get("step", 0) if resume else 0,
        ended=_ENDED.get(status["state"], ""), error=heard.error or _said(status["error"]) or ("not a number" if loss and not math.isfinite(loss) else ""),
    )


def _said(error: Any) -> str:
    return " ".join(str(error[part]) for part in ("type", "message") if error.get(part)) if isinstance(error, dict) else str(error or "")


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    run = _run(place, part)
    status = read_json(run / "status.json")
    # What is sent before the first step is thrown away by the trainer.
    if not status or status["state"] not in ("running", "paused") or status["progress"]["global_step"] < 1:
        return False
    write_json(run / "commands" / f"{time.time_ns()}_stop.json", {"command": "stop", "save": True, "save_state": True})
    return True
