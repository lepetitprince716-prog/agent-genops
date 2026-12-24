from __future__ import annotations

from pathlib import Path
from typing import Any

import folder_paths
import nodes as core
from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker, GraphBuilder

from ..hub import Call, Comfy, Trouble, places, texts
from . import own, partners
from .blocks import of_base
from .files import FOLDERS, Kind
from .fit import measure
from .gallery import gallery
from .library import Thing, library
from .on_sheets import with_sheet
from .worn import like, trigger

CATEGORY = "Underlight"


class ChooseBase(io.ComfyNode):
    """Loads a base model together with what reads the words for it and what turns its result into pixels."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightBase", display_name="Choose a base model", category=CATEGORY, enable_expand=True,
            description="Loads a base model, and with it what reads the words and what turns the result into pixels.",
            inputs=[io.Combo.Input("base", options=_names("base"))],
            outputs=[io.Model.Output(), io.Clip.Output(), io.Vae.Output()],
        )

    @classmethod
    def validate_inputs(cls, base: str) -> bool | str:
        call = _call()
        return True if library(call).find(call, "base", base) else call.say("trouble.base_gone", base=base)

    @classmethod
    def execute(cls, base: str) -> io.NodeOutput:
        call = _call()
        thing = _the(call, "base", base)
        found = partners.of(call, thing)
        graph = GraphBuilder()
        nodes = {name: graph.node(node["class_type"], name, **node["inputs"]) for name, node in found.nodes.items()}
        unknown = ExecutionBlocker(call.say("trouble.partners_unknown", base=thing.title))
        return io.NodeOutput(*(nodes[place[0]].out(place[1]) if place else unknown for place in found.outputs), expand=graph.finalize())


class ChooseStyle(io.ComfyNode):
    """Puts a style on a base model, and stops when it was made for another one."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightStyle", display_name="Choose a style", category=CATEGORY,
            description="Puts a style (LoRA) on a base model and hands on the words it waits for. It stops when the style was made for another model.",
            inputs=[
                io.Model.Input("model"), io.Combo.Input("style", options=_names("style")), io.Float.Input("strength", default=1, min=-5, max=5, step=0.05), io.Clip.Input("clip", optional=True),
            ],
            outputs=[io.Model.Output(), io.Clip.Output(), io.String.Output(display_name="trigger words")],
        )

    @classmethod
    def validate_inputs(cls, style: str) -> bool | str:
        call = _call()
        if library(call).find(call, "style", style):
            return True
        return call.say("trouble.style_gone", style=own.called(call, style) or style, nearest=", ".join(like(call, library(call), style)))

    @classmethod
    def execute(cls, model: Any, style: str, strength: float, clip: Any = None) -> io.NodeOutput:
        call = _call()
        thing = _the(call, "style", style)
        fit = measure(library(call).blocks(thing), of_base({name: tuple(weight.shape) for name, weight in model.model.state_dict().items()}))
        if fit.state == "other":
            raise RuntimeError(call.say("trouble.style_does_not_fit", style=thing.title, needs=fit.needs or call.say("drawers.another_model"), model=call.say("drawers.this_model")))
        if clip is None:
            return io.NodeOutput(*core.LoraLoaderModelOnly().load_lora_model_only(model, thing.file.name, strength), None, trigger(thing))
        return io.NodeOutput(*core.LoraLoader().load_lora(model, clip, thing.file.name, strength, strength), trigger(thing))


class ChoosePicture(io.ComfyNode):
    """A picture made on this computer, with the words it was made with."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightPicture", display_name="Choose a picture", category=CATEGORY,
            description="Loads a picture made on this computer, and hands on the words it was made with.",
            inputs=[io.String.Input("picture", placeholder="picture.png [output]", tooltip="A file in the output folder, or one in the input folder with [input] behind its name.")],
            outputs=[io.Image.Output(), io.Mask.Output(), io.String.Output(display_name="words")],
        )

    @classmethod
    def validate_inputs(cls, picture: str) -> bool | str:
        return True if picture and folder_paths.exists_annotated_filepath(_placed(picture)) else _call().say("trouble.no_such_picture_file", picture=picture)

    @classmethod
    def fingerprint_inputs(cls, picture: str) -> str:
        state = Path(folder_paths.get_annotated_filepath(_placed(picture))).stat()
        return f"{state.st_size}-{state.st_mtime_ns}"

    @classmethod
    def execute(cls, picture: str) -> io.NodeOutput:
        call = _call()
        found = gallery(call).find(folder_paths.get_annotated_filepath(_placed(picture)))
        known = with_sheet(call, found).memory if found else None
        return io.NodeOutput(*core.LoadImage().load_image(_placed(picture)), known.words or known.idea if known else "")


def _placed(picture: str) -> str:
    return picture if picture.endswith("]") else f"{picture} [output]"


def _names(kind: Kind) -> list[str]:
    return [name for folder in FOLDERS[kind] for name in folder_paths.get_filename_list(folder)]


def _the(call: Call, kind: Kind, name: str) -> Thing:
    thing = library(call).find(call, kind, name)
    if thing is None:
        raise Trouble("unknown_thing", given=name)
    return thing


def _call() -> Call:
    """ComfyUI runs nodes without saying who asked, so they speak the language this computer is set to."""
    start = places.last_start()
    return Call(texts.nearest(texts.computers()), "page", start.places, Comfy(start.url))
