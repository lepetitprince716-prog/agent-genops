from __future__ import annotations

import torch
from comfy_api.latest import io

from .. import finish
from .taking_over import MAY, take_over, told


class TakeOver(io.ComfyNode):
    """The way back for a model that draws the whole picture anew. The cut-out is the whole picture, so it comes back in the size that went in."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightTakeOver",
            display_name="Take over what may change",
            category="Underlight",
            description="Puts a redrawn picture back over the old one. What did not change keeps its own pixels, and it says what did.",
            inputs=[
                io.Image.Input("piece"),
                io.Custom("UNDERLIGHT_CUT").Input("cut"),
                io.Combo.Input("may_change", options=list(MAY), default=MAY[0], tooltip="What changed: every place that stayed the same keeps the old pixels. Light and colour: all lines and shapes stay. Everything: the picture as the model drew it."),
            ],
            outputs=[io.Image.Output("picture", display_name="picture")],
        )

    @classmethod
    def execute(cls, piece: torch.Tensor, cut, may_change: str) -> io.NodeOutput:
        old = cut.picture[:1, ..., :3]
        height, width = old.shape[1:3]
        before, results, facts = old[0].float().cpu().numpy(), [], []
        faces = finish.faces(before)
        for drawn in _sized(piece[..., :3], width, height):
            taken = take_over(before, drawn.float().cpu().numpy(), may_change)
            results.append(torch.from_numpy(taken.picture))
            facts.append({"moved": told(taken.moved, faces)})
        return io.NodeOutput(torch.stack(results).to(cut.picture), ui={"underlight_facts": facts})


def _sized(image: torch.Tensor, width: int, height: int) -> torch.Tensor:
    if image.shape[1:3] == (height, width):
        return image
    return torch.nn.functional.interpolate(image.movedim(-1, 1).float(), size=(height, width), mode="bicubic", antialias=True).movedim(1, -1).clamp(0, 1)
