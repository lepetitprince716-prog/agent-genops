from __future__ import annotations

from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui

from ..flats import areas_redrawn
from ..flats.areas import find_areas, of_hex
from ..flats.shading import shade as shade_of
from . import chart, kept
from .files import Drawing
from .laid import Laid, sized
from .line_nodes import DrawingType, place, texts

LaidType = io.Custom("UNDERLIGHT_FLATS")


class LayFlats(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightFlats",
            display_name="Flat colours under the lines",
            category="Underlight",
            description="Clean flat areas that reach under the lines. They take their colours from a coloured picture, or from the chart.",
            inputs=[
                DrawingType.Input("drawing"),
                io.Image.Input("coloured", optional=True, tooltip="The drawing as a model coloured it."),
                io.Boolean.Input("shadow", default=False, tooltip="Show the shadows of the coloured picture too. The PSD has them either way."),
                io.String.Input("palette", default="", tooltip="Use only these colours, such as #c23a2e #f4e9d8. Empty uses those of the coloured picture."),
                io.String.Input("areas", default="", tooltip="Areas that were found before. Empty finds them."),
                io.String.Input("colours", default="{}", tooltip='{"3": "#c23a2e"} paints area 3. {"#ffffff": "#f4e9d8"} changes every area of that colour.'),
                io.Boolean.Input("ground", default=True, optional=True, tooltip="Keep what the model painted on empty paper. Off: empty paper gets one colour, the one it has there most often. Only for a picture that was drawn anew."),
                io.Boolean.Input("redrawn", default=False, optional=True, tooltip="The model drew the whole picture anew, as models that edit a picture do. Its own closed lines say which colour belongs together."),
                io.Image.Input("like", optional=True, tooltip="The picture the colours should come from. A colour it does not have is exchanged for one it has. Only for a picture that was drawn anew, and not beside a palette."),
            ],
            outputs=[LaidType.Output("flats", display_name="flats"), io.Image.Output("picture", display_name="picture")],
        )

    @classmethod
    def execute(cls, drawing: Drawing, shadow: bool, palette: str, areas: str, colours: str, coloured: torch.Tensor | None = None, ground: bool = True, redrawn: bool = False, like: torch.Tensor | None = None) -> io.NodeOutput:
        guide = _colours(coloured)
        only = np.stack([of_hex(colour) for colour in palette.lower().split()]) / 255 if palette.strip() else None
        if areas:
            path = Path(folder_paths.get_annotated_filepath(areas))
            found, shade = kept.read(path.with_name(path.name.removesuffix(kept.AREAS) + ".png"))
        else:
            shade = None
            if guide is not None and redrawn:
                found, guide = areas_redrawn(drawing.marks, guide, only, ground, _colours(like))
            else:
                found = find_areas(drawing.marks, guide, only)
            if guide is not None:
                shape = found.labels.shape
                shade = shade_of(sized(guide, shape), found.picture(), sized(drawing.marks[..., 3:].repeat(3, 2), shape)[..., 0])
        laid = Laid(drawing, found.changed(chart.read(colours)), shade, shadow)
        return io.NodeOutput(laid, torch.from_numpy(laid.picture().astype(np.float32))[None])


def _colours(picture: torch.Tensor | None) -> np.ndarray | None:
    return picture[0, ..., :3].float().cpu().numpy() if picture is not None else None


class SaveFlats(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightSaveFlats",
            display_name="Save, with its layers",
            category="Underlight",
            description="A picture, and a PSD with lines, shadow, light and flats on layers.",
            inputs=[LaidType.Input("flats"), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, flats: Laid, filename_prefix: str) -> io.NodeOutput:
        path, subfolder = place(filename_prefix, flats.drawing.size)
        made = flats.save(path, texts(cls.hidden))
        return io.NodeOutput(ui=ui.SavedImages([ui.SavedResult(file.name, subfolder, io.FolderType.output) for file in made]))
