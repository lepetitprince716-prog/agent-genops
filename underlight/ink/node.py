from __future__ import annotations

import torch
from comfy_api.latest import io

from .hands import HANDS, WAYS, opened

DrawingType = io.Custom("UNDERLIGHT_DRAWING")


class Hand(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightHand",
            display_name="In this hand",
            category="Underlight",
            description="Puts in front of the words how the drawing is made: in pencil, with a fine pen, a brush, an even line, or one line only.",
            inputs=[
                io.String.Input("words", force_input=True),
                io.Combo.Input("hand", options=[*HANDS], default="pen"),
                io.Combo.Input("way", options=[*WAYS], default="tags", tooltip="What the model reads: tags, as Anima does, or whole sentences."),
            ],
            outputs=[io.String.Output("text", display_name="words")],
        )

    @classmethod
    def execute(cls, words: str, hand: str, way: str) -> io.NodeOutput:
        return io.NodeOutput(opened(words, hand, way))


class Ink(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightInk",
            display_name="Only the ink",
            category="Underlight",
            description="Takes the paper and every grey wash from a drawn line drawing and leaves the lines, twice as large.",
            inputs=[
                io.Image.Input("picture"),
                io.Combo.Input("hand", options=[*HANDS], default="pen"),
                io.Float.Input("weight", default=0.5, min=0, max=1, step=0.05, tooltip="How thick the lines are. 0.5 leaves them as they were drawn."),
            ],
            outputs=[DrawingType.Output("drawing", display_name="drawing")],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, hand: str, weight: float) -> io.NodeOutput:
        from ..drawings import files
        from ..trace import line_drawing

        return io.NodeOutput(files.in_ink(line_drawing(_on_white(picture[0].float()).cpu().numpy(), hand), weight))


def _on_white(picture: torch.Tensor) -> torch.Tensor:
    """Red, green and blue of a picture with one channel, three or four. What is see-through shows the paper."""
    colours, cover = picture[..., :3].expand(-1, -1, 3), picture[..., 3:]
    return colours * cover + (1 - cover) if picture.shape[-1] == 4 else colours
