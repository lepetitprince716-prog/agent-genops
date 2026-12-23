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
        from ..drawings.files import in_ink
        from .lines import line_drawing

        return io.NodeOutput(in_ink(line_drawing(picture[0, ..., :3].float().cpu().numpy(), hand), weight))
