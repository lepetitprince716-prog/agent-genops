from __future__ import annotations

from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io
from PIL import Image

from .. import finish
from ..hub import upright
from .taking_over import MAY, take_over, told

_GRID = 16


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


class Example(io.ComfyNode):
    """A second picture, or nothing. ComfyUI's own loader cannot be left empty, and a graph that is another one with every wish could not be shown as one sheet."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightExample",
            display_name="A second picture, if there is one",
            category="Underlight",
            inputs=[
                io.String.Input("picture", default="", tooltip="A picture in ComfyUI's input folder, or one of its output folder with [output] behind its name. Empty: none."),
                io.Float.Input("megapixels", default=1.0, min=0.05, max=4.0, step=0.01, advanced=True, tooltip="The size this model looks at best. Small, 0.09, gives its colours and none of its things."),
            ],
            outputs=[io.Image.Output("example", display_name="picture")],
        )

    @classmethod
    def fingerprint_inputs(cls, picture: str, megapixels: float) -> tuple[float, float]:
        return (_there(picture).stat().st_mtime if picture.strip() else 0, megapixels)

    @classmethod
    def validate_inputs(cls, picture: str) -> bool | str:
        return not picture.strip() or _there(picture).is_file() or f"There is no picture called {picture}."

    @classmethod
    def execute(cls, picture: str, megapixels: float) -> io.NodeOutput:
        if not picture.strip():
            return io.NodeOutput(None)
        with Image.open(_there(picture)) as opened:
            colours = upright(opened).convert("RGB")
        scale = min(1.0, (megapixels * 1024 * 1024 / (colours.width * colours.height)) ** 0.5)
        size = [max(1, round(side * scale / _GRID)) * _GRID for side in colours.size]
        return io.NodeOutput(torch.from_numpy(np.asarray(colours.resize(size, Image.Resampling.LANCZOS), np.float32) / 255)[None])


class LookAtExample(io.ComfyNode):
    """One more picture for a model that takes them one by one, such as FLUX.2. Without one the words go on as they are."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLookAtExample",
            display_name="Look at the second picture too",
            category="Underlight",
            inputs=[io.Conditioning.Input("conditioning"), io.Vae.Input("vae"), io.Image.Input("example", optional=True)],
            outputs=[io.Conditioning.Output("words", display_name="words")],
        )

    @classmethod
    def execute(cls, conditioning, vae, example: torch.Tensor | None = None) -> io.NodeOutput:
        if example is None:
            return io.NodeOutput(conditioning)
        import node_helpers

        return io.NodeOutput(node_helpers.conditioning_set_values(conditioning, {"reference_latents": [vae.encode(example[..., :3])]}, append=True))


def _there(picture: str) -> Path:
    return Path(folder_paths.get_annotated_filepath(picture.strip()))


def _sized(image: torch.Tensor, width: int, height: int) -> torch.Tensor:
    if image.shape[1:3] == (height, width):
        return image
    return torch.nn.functional.interpolate(image.movedim(-1, 1).float(), size=(height, width), mode="bicubic", antialias=True).movedim(1, -1).clamp(0, 1)
