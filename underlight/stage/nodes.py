from __future__ import annotations

import numpy as np
import torch
from comfy_api.latest import io

from . import pictures, scene


class SetTheStage(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightStage",
            display_name="Set the stage",
            category="Underlight",
            description="Grey shapes, jointed figures, one camera and one lamp, written down as JSON. Gives the pictures a model can follow, all in the size of the stage.",
            inputs=[io.String.Input("stage", default="{}", multiline=True, tooltip="The stage. It is set on the page or by your AI.")],
            outputs=[
                io.Image.Output("grey", display_name="grey picture"),
                io.Image.Output("depth", display_name="depth"),
                io.Image.Output("bodies", display_name="bodies"),
                io.Image.Output("regions", display_name="one colour each"),
                io.Image.Output("skeletons", display_name="skeletons"),
                io.Int.Output("width", display_name="width"),
                io.Int.Output("height", display_name="height"),
            ],
        )

    @classmethod
    def execute(cls, stage: str) -> io.NodeOutput:
        set_up = scene.read(stage or "{}")
        made = [_tensor(draw(set_up)) for draw in (pictures.grey, pictures.depth, pictures.bodies, pictures.regions, pictures.skeletons)]
        return io.NodeOutput(*made, *set_up.size)


def _tensor(picture: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(picture.astype(np.float32) / 255)[None]
