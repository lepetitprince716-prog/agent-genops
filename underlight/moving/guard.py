"""What keeps a long job from taking the computer with it."""
from __future__ import annotations

import re
from functools import partial
from pathlib import PurePath
from typing import Any

FEWEST_FREE = 0.6
"""GB. Below this Windows writes to the disk instead of working, and the mouse stands still."""
_HALF = re.compile(r"(?<![a-z])(high|low)(?![a-z])|(high|low)(?=noise)", re.IGNORECASE)
_PACKING = re.compile(r"(?<![a-z0-9])(fp\d+|bf16|int\d|nf4|e\dm\d(fn)?|scaled|mixed|q\d(_[a-z0-9])*|rank_?\d+|kj|comfyui|v(?=\d))(?![a-z])")


class MemoryRanOut(RuntimeError):
    pass


def half_of(name: str) -> str:
    found = _HALF.search(PurePath(name.replace("\\", "/")).name)
    return found[0].lower() if found else ""


def _family(name: str) -> str:
    """Whose model it is and what for. The two files of a pair may be made small in different ways and come from different days, so numbers do not count."""
    return re.sub(r"[^a-z]", "", _PACKING.sub("", _HALF.sub("", PurePath(name.replace("\\", "/")).stem.lower())))


def wrong_pair(first: str, second: str) -> str:
    """Why these two files do not belong together, or nothing. Names that do not say what they are get the benefit of the doubt."""
    halves = half_of(first), half_of(second)
    if halves == ("low", "high"):
        return f"The two are swapped: {first} is the low noise model."
    if first == second and first != "none" or halves[0] and halves[0] == halves[1]:
        return f"Both are the {halves[0] or 'same'} half of the pair. One high noise and one low noise file are needed."
    if all(halves) and _family(first) != _family(second):
        return f"{first} and {second} are not made for each other."
    return ""


def watch_memory() -> None:
    """End the job while the computer can still say so. What is free and what can still be moved to the disk count together: only without both does everything stand still."""
    import psutil

    here = psutil.virtual_memory()
    if here.available / 2**30 < FEWEST_FREE and psutil.swap_memory().percent > 90:
        raise MemoryRanOut(f"{here.available / 2**30:.1f} GB of {here.total / 2**30:.0f} GB are left")


def stops_between_blocks(model: Any) -> Any:
    """ComfyUI looks for a stop before each step. A step of a clip takes up to a minute, so it is looked for in every layer."""
    import comfy.model_management

    def look(before: Any, given: dict[str, Any], extra: dict[str, Any]) -> Any:
        comfy.model_management.throw_exception_if_processing_interrupted()
        return before(given, extra) if before else extra["original_block"](given)

    blocks = getattr(getattr(model.model, "diffusion_model", None), "blocks", None)
    if blocks is None:
        return model
    model = model.clone()
    there = model.model_options.get("transformer_options", {}).get("patches_replace", {}).get("dit", {})
    for number in range(len(blocks)):
        model.set_model_patch_replace(partial(look, there.get(("double_block", number))), "dit", "double_block", number)
    return model
