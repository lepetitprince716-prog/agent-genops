"""What data cannot say of musubi-tuner."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ....hub import places
from ... import recipes
from .. import Plan

_VOCABULARY = "models--Qwen--Qwen3-VL-4B-Instruct"
_FROM_COMFY = ("vocab.json", "merges.txt", "tokenizer_config.json")


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    settings = files["train.toml"]
    if warmup := settings.get("lr_warmup_steps"):
        # A number with a point is taken for a share of the whole training.
        settings["lr_warmup_steps"] = warmup if warmup < 1 else int(warmup)
        if settings.get("lr_scheduler") == "constant":
            settings["lr_scheduler"] = "constant_with_warmup"
    own = settings.get("optimizer_args", [])
    if settings.get("optimizer_type") == "adafactor" and not any(text.startswith("relative_step") for text in own):
        # Left to itself it finds a pace of its own, throws our learning rate away and refuses to warm up.
        settings["optimizer_args"] = ["relative_step=False", "scale_parameter=False", *own]
    if blocks := settings.get("blocks_to_swap"):
        # Two have to stay on the card. It refuses more, and only once the model is loaded.
        settings["blocks_to_swap"] = min(blocks, recipes.bases()[plan.base]["blocks"] - 2)
    if plan.run and not plan.practice:
        _vocabulary(Path(plan.run) / "hub")
    return files


def leaves_out(plan: Plan) -> list[str]:
    """What it takes without a word and makes nothing of: what counts only when timesteps are chosen in another way, restarts and a curve without the number that shapes them. A shift or scale of 1 asks for nothing."""
    way, now = plan.values.get("timesteps"), plan.values
    idle = {
        "shift": way != "shift" and now.get("shift", 1) != 1,
        "timestep_scale": way in ("uniform", "sigma") and now.get("timestep_scale", 1) != 1,
        "weighting": way != "sigma" and now.get("weighting") in ("logit_normal", "mode"),
        "scheduler": now.get("scheduler") in ("cosine_with_restarts", "polynomial"),
    }
    return [word for word, counts_for_nothing in idle.items() if counts_for_nothing]


def runs(plan: Plan, runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """After a pause the pictures and words of the first start still lie there prepared."""
    return [run for run in runs if run["does"] == "train"] if plan.resume else runs


def _vocabulary(hub: Path) -> None:
    """It asks Hugging Face for the word list of the text encoder. ComfyUI brings the same list, so it is laid where the trainer looks first and nothing goes online."""
    there = hub / _VOCABULARY / "snapshots" / "comfyui"
    last = places.last_start()
    here = (last.places if last else places.guessed()).comfy / "comfy" / "text_encoders" / "qwen25_tokenizer"
    if (there / "config.json").is_file() or not all((here / name).is_file() for name in _FROM_COMFY):
        return
    there.mkdir(parents=True, exist_ok=True)
    for name in _FROM_COMFY:
        (there / name).write_bytes((here / name).read_bytes())
    (hub / _VOCABULARY / "refs").mkdir(exist_ok=True)
    (hub / _VOCABULARY / "refs" / "main").write_text("comfyui", encoding="utf-8")
    (there / "config.json").write_text(json.dumps({"model_type": "qwen3_vl"}), encoding="utf-8")
