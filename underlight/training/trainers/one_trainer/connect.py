"""What data cannot say of OneTrainer: it dates its files, counts batches where others count steps, and calls some of our words by two of its own."""
from __future__ import annotations

import re
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import Plan, Seen, hearing

_STATE = re.compile(r"style-.*-backup-(\d+)-\d+-\d+")
_STYLE = re.compile(r"style-.*-save-(\d+)-\d+-\d+\.safetensors")
# Written last of all.
_WHOLE = "onetrainer_config/args.json"


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    told = files["config.json"]
    told["resolution"] = str(told["resolution"])
    if told["learning_rate_warmup_steps"] > 1:
        told["learning_rate_warmup_steps"] *= told["gradient_accumulation_steps"]
    if "noising_weight" in told:
        told["noising_weight"] = round(told["noising_weight"] - 1, 4)
    if "loss_weight_strength" in told:
        told["loss_weight_fn"] = "MIN_SNR_GAMMA"
    if "ema_decay" in told:
        told |= {"ema": "GPU", "ema_update_step_interval": 1}
    told["continue_last_backup"] = bool(plan.resume)
    if plan.resume:
        told["clear_cache_before_training"] = False
    if plan.here:
        _aside(Path(plan.here) / "work")
    return files


def _aside(work: Path) -> None:
    """It goes on from the newest state by name, also from one that was cut off while it was written."""
    for state in (work / "backup").glob("style-*"):
        if not (state / _WHOLE).is_file():
            (work / "cut").mkdir(exist_ok=True)
            state.replace(work / "cut" / f"{time.time_ns()}")


def seen(plan: Plan, place: Path, part: int) -> Seen:
    heard = hearing.hear(plan, place, part)
    work, gather = place / "run" / "all" / "work", plan.values.get("gather") or 1
    versions = {step // gather: str(file) for step, file in _dated(work / "save", _STYLE) if hearing.whole(file)} | dict(heard.versions)
    step, state = max(((step // gather, str(state)) for step, state in _dated(work / "backup", _STATE) if (state / _WHOLE).is_file()), default=(0, ""))
    return replace(heard, step=max(heard.step, step), versions=tuple(sorted(versions.items())), resume=state, resume_step=step)


def _dated(folder: Path, shape: re.Pattern[str]) -> list[tuple[int, Path]]:
    try:
        return [(int(found[1]), path) for path in folder.iterdir() if (found := shape.fullmatch(path.name))]
    except OSError:
        return []
