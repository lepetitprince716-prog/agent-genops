from __future__ import annotations

import numpy as np
import torch
from comfy_api.latest import io, ui

from ..hub import Trouble, places, texts
from . import photo, pictures, scene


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
        try:
            set_up = scene.read(stage or "{}")
        except Trouble as trouble:
            raise ValueError(texts.say(texts.nearest(texts.computers()), f"trouble.{trouble.code}", **trouble.facts)) from None
        made = [_tensor(draw(set_up)) for draw in (pictures.grey, pictures.depth, pictures.bodies, pictures.regions, pictures.skeletons)]
        return io.NodeOutput(*made, *set_up.size, ui=ui.PreviewImage(made[0], cls=cls))


class TakePose(io.ComfyNode):
    """The end of the small graph that `take_pose` runs. The page waits for the file it writes."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightTakePose",
            display_name="Take the pose",
            category="Underlight",
            description="Turns the places of a body found in a picture into the pose of a jointed figure. With depth it knows better what is nearer.",
            inputs=[io.Custom("POSE_KEYPOINT").Input("keypoints"), io.String.Input("name", default=""), io.Custom("DA3_GEOMETRY").Input("depth", optional=True)],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, keypoints, name: str, depth=None) -> io.NodeOutput:
        photo.keep(places.inside().data, name, photo.largest(keypoints[0], depth["depth"][0].float().cpu().numpy() if depth else None))
        return io.NodeOutput()


def _tensor(picture: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(picture.astype(np.float32) / 255)[None]
