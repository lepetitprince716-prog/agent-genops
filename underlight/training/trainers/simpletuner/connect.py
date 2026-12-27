"""What data cannot say of SimpleTuner: its cosine takes the warm-up for the length of its swing, one optimizer goes its own way with the learning rate, and its old settings count otherwise than we do."""
from __future__ import annotations

import math
from typing import Any

from .. import Plan

# One way to learn, in several packages.
_SAME = {"adamw_bf16": "torch-adamw", "bnb-adamw": "torch-adamw", "optimi-adamw": "torch-adamw", "ao-adamw8bit": "bnb-adamw8bit", "optimi-lion": "bnb-lion"}


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    told = files["config.json"]
    # It takes no fractions here.
    if "snr_gamma" in told:
        told["snr_gamma"] = max(1, round(told["snr_gamma"]))
    if warmup := told.get("lr_warmup_steps"):
        told["lr_warmup_steps"] = round(warmup * plan.total if warmup < 1 else warmup)
        if told.get("lr_scheduler") == "constant":
            told["lr_scheduler"] = "constant_with_warmup"
    # Left alone it comes down within a thousand steps, however long the training is, and then goes up again.
    if told.get("lr_scheduler") == "cosine" and not _alone(plan):
        told["lr_warmup_steps"] = plan.total
    return files


def leaves_out(plan: Plan) -> list[str]:
    scheduler = plan.values.get("scheduler", "constant")
    ignored = {"scheduler": _alone(plan) and not scheduler.startswith("constant"), "warmup": plan.values.get("warmup") and scheduler == "cosine" and not _alone(plan), "seed": plan.values.get("seed") == 0}
    return [word for word, so in ignored.items() if so]


def as_today(told: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """What it counts or measures otherwise than we do, and what does nothing beside another setting."""
    told, idle = dict(told), {}
    if "checkpointing_steps" in told:
        told.setdefault("checkpoint_step_interval", told.pop("checkpointing_steps"))
    if told.get("optimizer") in _SAME:
        told["optimizer"] = _SAME[told["optimizer"]]
    for name in list(told):
        above, _, own = name.rpartition(".")
        if own == "repeats":
            # The first look does not count for it.
            told[f"{above}.num_repeats".lstrip(".")] = int(told.pop(name)) + 1
        elif own == "resolution" and told.get(f"{name}_type") == "area":
            told[name] = 64 * round(math.sqrt(float(told[name]) * 1e6) / 64)
    if told.get("lr_scheduler") == "cosine" and "lr_warmup_steps" in told:
        idle["lr_warmup_steps"] = told.pop("lr_warmup_steps")
    if "noise_offset" in told and str(told.get("offset_noise")).lower() != "true":
        idle["noise_offset"] = told.pop("noise_offset")
    return told, idle


def _alone(plan: Plan) -> bool:
    """This one warms up by itself and is given no scheduler."""
    return plan.values.get("optimizer") == "adamw_schedulefree"
