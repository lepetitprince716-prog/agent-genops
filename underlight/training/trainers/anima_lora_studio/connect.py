"""What data cannot say of AnimaLoraStudio: it wants a text encoder as a folder with its word list, and ComfyUI's file is the model alone. And it goes on without learning when the loss stops being a number."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import Plan, Seen, hearing
from ..handing import slashed

# The folders its own window fetches, below `models`, the one it takes by itself first.
_TEXT_ENCODERS = {
    "anima": ["text_encoders"],
    "krea2": ["text_encoders/Qwen_Qwen3-VL-4B-Instruct", "text_encoders/qwen3vl-4b-fp8"],
    "moss": ["text_encoders/moss-qwen3.5-9b-int8", "text_encoders/OpenMOSS-Team_MOSS-Image-Base-text_encoder"],
}
_LEARNS_NOTHING = "was skipped on NaN/Inf"


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    folders = [Path(plan.source) / "models" / name for name in _TEXT_ENCODERS[plan.base]]
    files["settings.yaml"]["text_encoder_path"] = slashed(next((folder for folder in folders if (folder / "config.json").is_file()), folders[0]))
    return files


def seen(plan: Plan, place: Path, part: int) -> Seen:
    heard, said = hearing.hear(plan, place, part), hearing.tail(hearing.log_of(place, part))
    return replace(heard, error="not a number") if said.rfind(_LEARNS_NOTHING) > said.rfind(" step=") else heard
