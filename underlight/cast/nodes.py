from __future__ import annotations

from itertools import zip_longest

import torch
from comfy_api.latest import io

from ..hub import events, places
from . import figure


class KeepFigure(io.ComfyNode):
    """Somebody along their outline, kept for the desk."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightFigure",
            display_name="Cut out for the desk",
            category="Underlight",
            inputs=[io.Image.Input("picture"), io.Mask.Input("outline"), io.String.Input("key"), io.String.Input("asked", default="")],
            outputs=[],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, outline: torch.Tensor, key: str, asked: str) -> io.NodeOutput:
        figure.keep_cut(places.inside().data, key, picture[0, ..., :3].float().cpu().numpy(), outline[0].float().cpu().numpy())
        events.tell("cast")
        return io.NodeOutput()


class StillThem(io.ComfyNode):
    """Holds the finished picture against those it shows, and tells what it cannot find again. The picture goes through as it is."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightStillThem",
            display_name="Is it still them",
            category="Underlight",
            description="Looks for the strong colours of each figure in the new picture and says which are gone.",
            inputs=[io.Image.Input("picture"), io.String.Input("names", default="", tooltip="Their names in this order, with commas between them."), *(io.Image.Input(f"figure_{number}", optional=True) for number in (1, 2, 3))],
            outputs=[io.Image.Output("same", display_name="picture")],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, names: str = "", figure_1: torch.Tensor | None = None, figure_2: torch.Tensor | None = None, figure_3: torch.Tensor | None = None) -> io.NodeOutput:
        from . import colours

        there = [(one[0, ..., :3].float().cpu().numpy(), name.strip()) for one, name in zip_longest((figure_1, figure_2, figure_3), names.split(",")[:3], fillvalue="") if isinstance(one, torch.Tensor)]
        figures, called = [one for one, _ in there], [name for _, name in there]
        return io.NodeOutput(picture, ui={"underlight_facts": [colours.told(figures, called, one[..., :3].float().cpu().numpy()) for one in picture]})
