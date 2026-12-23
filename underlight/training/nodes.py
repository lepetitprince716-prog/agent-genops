from __future__ import annotations

from pathlib import Path

from comfy_api.latest import io

from . import card
from .files import read_json


def _file(training: str, version: str) -> Path:
    import folder_paths

    place = Path(folder_paths.get_user_directory()) / "underlight" / "training" / training
    job = read_json(place / "job.json") if training.isalnum() else None
    for known in ((job or {}).get("run") or {}).get("versions", ()):
        if known["id"] == version:
            return place / known["file"]
    raise ValueError(f"training {training} has no version {version}")


class TrainedStyle(io.ComfyNode):
    """A version that is still being compared. ComfyUI's own loader only knows files of the styles folder."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightTrainedStyle", display_name="Style in the making", category="Underlight",
            inputs=[io.Model.Input("model"), io.String.Input("training"), io.String.Input("version"), io.Float.Input("strength", default=1.0, min=-4, max=4, step=0.05)],
            outputs=[io.Model.Output()],
        )

    @classmethod
    def execute(cls, model, training: str, version: str, strength: float) -> io.NodeOutput:
        import comfy.sd
        import comfy.utils

        weights = comfy.utils.load_torch_file(str(_file(training, version)), safe_load=True)
        return io.NodeOutput(comfy.sd.load_lora_for_models(model, None, weights, strength, 0)[0])


class PracticePicture(io.ComfyNode):
    """Stands in for a model while the way is tried without one: the later the version, the more ink and dots."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightPracticePicture", display_name="Practice picture", category="Underlight",
            inputs=[io.String.Input("words"), io.Int.Input("seed", min=0, max=2**48), io.Int.Input("width"), io.Int.Input("height"), io.String.Input("training"), io.String.Input("version"), io.Float.Input("strength")],
            outputs=[io.Image.Output()],
        )

    @classmethod
    def execute(cls, words: str, seed: int, width: int, height: int, training: str, version: str, strength: float) -> io.NodeOutput:
        import numpy as np
        import torch

        from .practice.painting import paint

        learnt = strength * min(1, int(version.removeprefix("v")) / 5) if version and _file(training, version) else 0
        image = paint(words, seed, width, height, learnt)
        return io.NodeOutput(torch.from_numpy(np.asarray(image, dtype=np.float32) / 255)[None])


def nodes() -> list:
    return [TrainedStyle, *([PracticePicture] if card.practising() else [])]
