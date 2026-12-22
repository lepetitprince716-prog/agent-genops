from __future__ import annotations

import hashlib
import random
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
        from PIL import Image, ImageDraw, ImageFilter

        learnt = strength * min(1, int(version.removeprefix("v")) / 5) if version and _file(training, version) else 0
        rng = random.Random(int(hashlib.sha256(f"{words}{seed}".encode()).hexdigest(), 16))
        tones = [(238, 226, 200), (226, 120, 84), (74, 110, 130), (240, 190, 90), (120, 150, 110)]
        image = Image.new("RGB", (width, height), tones[0])
        draw = ImageDraw.Draw(image)
        ground = int(height * rng.uniform(0.6, 0.8))
        draw.rectangle((0, ground, width, height), fill=rng.choice(tones[1:]))
        for _ in range(4):
            x, y, size = rng.randint(80, width - 80), rng.randint(ground - 260, ground), rng.randint(60, 180)
            shape = rng.choice((draw.ellipse, draw.rectangle))
            shape((x - size, y - size, x + size, y + size), fill=rng.choice(tones[1:]), outline=(40, 34, 48) if learnt else None, width=round(16 * learnt))
            for step in range(0, round(size * learnt), 18):
                for down in range(0, size, 18):
                    draw.ellipse((x + step, y + down, x + step + 5, y + down + 5), fill=(40, 34, 48))
        image = image.filter(ImageFilter.GaussianBlur(14 * max(0, 1 - learnt)))
        return io.NodeOutput(torch.from_numpy(np.asarray(image, dtype=np.float32) / 255)[None])


def nodes() -> list:
    return [TrainedStyle, *([PracticePicture] if card.practising() else [])]
