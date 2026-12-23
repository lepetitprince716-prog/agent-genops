from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui

from ..circle import pixels
from ..hub import places
from . import lamps, shade, store
from .forms import Forms, forms

_LOADERS = ("LoadImage", "LoadImageOutput")


@dataclass(frozen=True)
class Seen:
    """The forms of a picture and the file it came from, if it came straight from one."""

    forms: Forms
    file: Path | None


@dataclass(frozen=True)
class Light:
    seen: Seen
    lamps: tuple[lamps.Lamp, ...]
    background: bool

    def on(self, picture: np.ndarray) -> np.ndarray:
        return shade.gain(self.seen.forms, self.lamps, self.background, picture.shape[:2])


SeenType = io.Custom("UNDERLIGHT_FORMS")
LightType = io.Custom("UNDERLIGHT_LIGHT")


class FeelForms(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightForms",
            display_name="Feel the forms",
            category="Underlight",
            description="Turns depth into what a lamp needs: where every surface looks, what stands before what, and what is far away. Kept for each picture, so depth is worked out only once.",
            inputs=[io.Image.Input("picture"), io.Custom("DA3_GEOMETRY").Input("depth", lazy=True)],
            outputs=[SeenType.Output("forms", display_name="forms")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
            is_output_node=True,
        )

    @classmethod
    def check_lazy_status(cls, picture: torch.Tensor, depth=None) -> list[str]:
        return [] if depth is not None or cls._kept(_file(cls.hidden)) else ["depth"]

    @classmethod
    def execute(cls, picture: torch.Tensor, depth=None) -> io.NodeOutput:
        file = _file(cls.hidden)
        if known := cls._kept(file):
            return io.NodeOutput(Seen(known, file))
        found = forms(picture[0, ..., :3].float().cpu().numpy(), depth["depth"][0].float().cpu().numpy(), depth["sky"][0].float().cpu().numpy() if "sky" in depth else None)
        if file:
            store.write(places.inside().data, store.key_of(file), found)
        return io.NodeOutput(Seen(found, file))

    @classmethod
    def _kept(cls, file: Path | None) -> Forms | None:
        return store.read(places.inside().data, store.key_of(file)) if file else None


class PlaceLamps(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLamps",
            display_name="Light it",
            category="Underlight",
            description="One or two lamps over the picture. Only light and shade change. A second lamp with strength 0 is off.",
            inputs=[
                io.Image.Input("picture"), SeenType.Input("forms"),
                *_sliders("", lamps.Lamp()), *_sliders(lamps.SECOND, lamps.OFF),
                io.Boolean.Input("background", default=False, tooltip="Also light what lies far away, such as the sky."),
            ],
            outputs=[io.Image.Output("result", display_name="lit picture"), LightType.Output("light", display_name="light")],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, forms: Seen, background: bool, **values: float) -> io.NodeOutput:
        light = Light(forms, lamps.from_node(values), background)
        original = picture[..., :3].float().cpu().numpy()
        lit = np.stack([shade.brighten(one, light.on(one)) for one in original])
        return io.NodeOutput(torch.from_numpy(lit), light)


class KeepLight(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepLight",
            display_name="Save, in the picture's own bits",
            category="Underlight",
            description="Puts the light into the original file's own pixels: 8 or 16 bits, transparency and colour profile stay.",
            inputs=[io.Image.Input("picture"), LightType.Input("light"), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, light: Light, filename_prefix: str) -> io.NodeOutput:
        shown = picture[0, ..., :3].float().cpu().numpy()
        original = pixels.read(light.seen.file) if light.seen.file else None
        if original is None or original.size != (shown.shape[1], shown.shape[0]):
            values = pixels.Pixels((shown * 255).round().clip(0, 255).astype(np.uint8))
        else:
            colours = original.shares()
            gain = light.on(colours)
            values = original.with_change((np.abs(gain - 1) > 1e-4).any(-1), shade.brighten(colours, gain))
        folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), shown.shape[1], shown.shape[0])
        file = f"{name}_{count:05}_.png"
        pixels.write(Path(folder) / file, replace(values, texts=_texts(cls.hidden)))
        return io.NodeOutput(ui=ui.SavedImages([ui.SavedResult(file, subfolder, io.FolderType.output)]))


def _sliders(before: str, start: lamps.Lamp) -> list[io.Float.Input]:
    said = {
        "x": "0 is the left edge of the picture, 1 the right edge.", "y": "0 is the upper edge, 1 the lower edge.",
        "front": "1 stands before the picture, 0 beside what is drawn, -1 behind it.", "strength": "The stronger the lamp, the deeper the shade.",
        "warm": "1 is warm like a candle, -1 cold like the moon.", "hard": "0 is a soft lamp, 1 a hard one.",
    }
    return [
        io.Float.Input(before + name, default=getattr(start, name), min=lamps.LIMITS[name][0], max=lamps.LIMITS[name][1], step=0.01, display_mode=io.NumberDisplay.slider, tooltip=said[name])
        for name in lamps.NAMES
    ]


def _file(hidden: io.HiddenHolder) -> Path | None:
    prompt = hidden.prompt or {}
    source = prompt.get(hidden.unique_id, {}).get("inputs", {}).get("picture")
    node = prompt.get(source[0], {}) if isinstance(source, list) else {}
    name = node.get("inputs", {}).get("image")
    if node.get("class_type") not in _LOADERS or not isinstance(name, str):
        return None
    return Path(folder_paths.get_annotated_filepath(name, folder_paths.get_output_directory() if node["class_type"] == "LoadImageOutput" else None))


def _texts(hidden: io.HiddenHolder) -> dict[str, str]:
    from comfy.cli_args import args

    if args.disable_metadata:
        return {}
    return {name: json.dumps(value) for name, value in {"prompt": hidden.prompt, **(hidden.extra_pnginfo or {})}.items() if value}
