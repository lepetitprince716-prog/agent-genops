"""What data cannot say of SimpleTuner: its cosine takes the warm-up for the length of its swing, and one optimizer goes its own way with the learning rate."""
from __future__ import annotations

from typing import Any

from .. import Plan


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


def _alone(plan: Plan) -> bool:
    """This one warms up by itself and is given no scheduler."""
    return plan.values.get("optimizer") == "adamw_schedulefree"
