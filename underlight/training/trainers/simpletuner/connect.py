"""What data cannot say of SimpleTuner: its cosine takes the warm-up for the length of its swing, and one optimizer goes its own way with the learning rate."""
from __future__ import annotations

from typing import Any

from .. import Plan


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    told = files["config.json"]
    # Left alone it comes down within a thousand steps, however long the training is, and then goes up again.
    if told.get("lr_scheduler") == "cosine" and not _alone(plan):
        told["lr_warmup_steps"] = plan.total
    return files


def leaves_out(plan: Plan) -> list[str]:
    scheduler = plan.values.get("scheduler", "")
    if _alone(plan):
        return [] if scheduler.startswith("constant") else ["scheduler"]
    return ["warmup"] if plan.values.get("warmup") and scheduler in ("constant", "cosine") else []


def _alone(plan: Plan) -> bool:
    """This one warms up by itself and is given no scheduler."""
    return plan.values.get("optimizer") == "adamw_schedulefree"
