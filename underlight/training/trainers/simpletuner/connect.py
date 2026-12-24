"""What data cannot say of SimpleTuner."""
from __future__ import annotations

from typing import Any

from .. import Plan


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    settings = files["config.json"]
    if warmup := settings.get("lr_warmup_steps"):
        # It knows whole steps alone, and "constant" of the older versions begins without them.
        settings["lr_warmup_steps"] = round(warmup * plan.total if warmup < 1 else warmup)
        if settings.get("lr_scheduler") == "constant":
            settings["lr_scheduler"] = "constant_with_warmup"
    return files
