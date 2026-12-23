from __future__ import annotations

import time
from dataclasses import replace
from io import BytesIO

import numpy as np
import torch
from comfy.utils import ProgressBar
from comfy_api.latest import Types, io
from comfy_extras.nodes_save_3d import get_mesh_batch_item
from PIL import Image

from ..hub import places
from . import bones, drawing, form, glb, likeness

_MOST_PLACES = 1_500_000


class OnTheWay(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        thing = io.MatchType.Template("thing", [io.Image, io.Voxel, io.Mesh])
        return io.Schema(
            node_id="UnderlightOnTheWay",
            display_name="First sight",
            category="Underlight",
            description="Shows what is there so far while the rest is being made, and hands it on unchanged.",
            inputs=[io.MatchType.Input("thing", template=thing)],
            outputs=[io.MatchType.Output(template=thing, display_name="the same")],
        )

    @classmethod
    def execute(cls, thing) -> io.NodeOutput:
        picture = _cut_out(thing) if isinstance(thing, torch.Tensor) else _form_so_far(thing)
        ProgressBar(1).update_absolute(1, 1, ("JPEG", Image.fromarray(picture), 768))
        return io.NodeOutput(thing)


def _cut_out(pictures: torch.Tensor) -> np.ndarray:
    return (pictures[0, ..., :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)


def _form_so_far(thing) -> np.ndarray:
    if isinstance(thing, Types.VOXEL):
        cells = torch.nonzero(thing.data[0] > 0)[:, -3:].cpu().numpy()
        return drawing.first_blocks(np.stack([cells[:, 0], cells[:, 2], -cells[:, 1]], 1)) if len(cells) else np.full((64, 64, 3), 38, np.uint8)
    points = get_mesh_batch_item(thing, 0)[0]
    return drawing.first_sight(points[:: max(1, len(points) // _MOST_PLACES)].cpu().numpy().astype(np.float64))


class KeepSolid(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepSolid",
            display_name="Keep the 3D model",
            category="Underlight",
            description="Stands it on its foot, gives it its size and keeps it as one GLB file with a picture of it.",
            inputs=[
                io.MultiType.Input("model_3d", types=[io.Mesh, io.File3DGLB, io.File3DAny], tooltip="A mesh or a GLB file."),
                io.Float.Input("longest_side", default=20.0, min=0.0, max=2000.0, step=0.5, tooltip="How long its longest side is, in centimetres. 0 keeps the size it has."),
                io.String.Input("name", default="thing", tooltip="What it is called in Blender or a game engine."),
                io.String.Input("filename_prefix", default="underlight/solid"),
                io.File3DGLB.Input("before", optional=True, tooltip="What it was made from, to be shown from the same side."),
            ],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, model_3d, longest_side: float, name: str, filename_prefix: str, before=None) -> io.NodeOutput:
        solid = _of_mesh(model_3d) if isinstance(model_3d, Types.MESH) else glb.read(model_3d.get_bytes())
        solid = form.standing(form.with_looks(solid), longest_side)
        if before is not None:
            solid = replace(bones.eased(bones.named(solid)) if bones.bends(solid) else solid, shown=glb.read(before.get_bytes(), pictures=False).shown)
        output = places.inside().output
        stem = f"{filename_prefix}-{time.time_ns():x}"
        path = output / f"{stem}.glb"
        path.parent.mkdir(parents=True, exist_ok=True)
        glb.write(solid, path, name.strip()[:60] or "thing")
        Image.fromarray(drawing.shown(f"{stem}.glb")).save(output / f"{stem}.png")
        folder, _, file = stem.rpartition("/")
        there = {"subfolder": folder, "type": "output"}
        return io.NodeOutput(ui={"images": [{"filename": f"{file}.png", **there}], "3d": [{"filename": f"{file}.glb", **there}], "underlight_facts": [{}, form.facts(solid)]})


def _of_mesh(mesh) -> glb.Solid:
    points, faces, _, spots, looks = get_mesh_batch_item(mesh, 0)
    if not len(points) or not len(faces):
        raise ValueError("nothing_solid")
    skins = {which: _cut_out(picture) for which, picture in (("colour", mesh.texture), ("bumps", mesh.normal_map), ("shine", mesh.metallic_roughness)) if picture is not None}
    given = [None if one is None else one.cpu().numpy() for one in (looks, spots)]
    return glb.Solid(points.cpu().numpy().astype(np.float64), faces.cpu().numpy().astype(np.int64), *given, skins=skins)


class LikePicture(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLikePicture",
            display_name="Like in the picture",
            category="Underlight",
            description="Finds the side the picture shows, so that the 3D model begins from there, and brings its colours back to those of the picture.",
            inputs=[
                io.Mesh.Input("mesh"),
                io.Image.Input("cut_out", tooltip="The thing alone, on black."),
                io.Image.Input("picture", optional=True, tooltip="The whole picture, for the ground it stands on."),
            ],
            outputs=[io.File3DGLB.Output(display_name="model_3d")],
        )

    @classmethod
    def execute(cls, mesh, cut_out, picture=None) -> io.NodeOutput:
        solid = likeness.like(_of_mesh(mesh), _cut_out(cut_out), None if picture is None else _cut_out(picture))
        return io.NodeOutput(Types.File3D(BytesIO(glb.told(solid, "thing")), file_format="glb"))


class OpenSolid(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightOpenSolid",
            display_name="Open a 3D model",
            category="Underlight",
            description="A GLB file from ComfyUI's output folder.",
            inputs=[io.String.Input("file", default="")],
            outputs=[io.File3DGLB.Output(display_name="model_3d")],
        )

    @classmethod
    def execute(cls, file: str) -> io.NodeOutput:
        from .keeping import path_of

        return io.NodeOutput(Types.File3D(str(path_of(file)), file_format="glb"))
