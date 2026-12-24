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
                io.String.Input("words", force_input=True, tooltip="What is to be seen. Nothing about pens, ink or paper: the hand says that."),
                io.Combo.Input(
                    "hand", options=[*HANDS], default="pen",
                    tooltip="pencil: pressed harder here and lighter there. pen: thin and crisp. brush: from thick to thin. "
                    "even: one width and closed outlines, for colouring. one: a single line that never breaks.",
                ),
                io.Combo.Input("way", options=[*WAYS], default="tags", tooltip="What the model reads: tags, as Anima does, or whole sentences, as MOSS-Image and Krea 2 do."),
            ],
            outputs=[io.String.Output("text", display_name="words", tooltip="The hand and then your words, for the node that reads them, such as CLIP Text Encode.")],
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
            description="Takes paper, washes and specks from a line drawing, your own or one that a model drew, and leaves the lines, twice as large. Needs no model.",
            inputs=[
                io.Image.Input("picture", tooltip="Dark lines on a light ground. Of several pictures only the first is taken."),
                io.Combo.Input(
                    "hand", options=[*HANDS], default="pen",
                    tooltip="How it was drawn. pencil: a line pressed more lightly than the others stays lighter. pen, brush: every line comes out black. "
                    "even, one: every line comes out black, and a large black shape becomes its outline.",
                ),
                io.Float.Input("weight", default=0.5, min=0, max=1, step=0.05, tooltip="How thick the lines are. 0.5 leaves them as they were drawn."),
            ],
            outputs=[DrawingType.Output("drawing", display_name="drawing", tooltip="The lines with nothing behind them, for nodes that take a drawing, such as the one that saves lines.")],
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
