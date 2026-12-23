from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui

from ..circle import cutting, pixels
from . import parts, places
from .larger import larger
from .places import areas as regions

_LOADERS = ("LoadImage", "LoadImageOutput")
_SMALL_CARD = 10 * 2**30
_FIND = {"faces": ("face",), "hands": ("hand",), "faces and hands": ("face", "hand"), "eyes": ("eye",)}


def network(name: str) -> Path:
    """Some people sort their models into folders of their own, and ComfyUI lists no ONNX files."""
    found = next((path for root in folder_paths.get_folder_paths("detection") for path in Path(root).rglob(name)), None)
    if found is None:
        raise FileNotFoundError(f"{name} is not in ComfyUI's folder models/detection.")
    return found


class FindParts(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightFindParts",
            display_name="Find faces and hands",
            category="Underlight",
            description="Finds the places in a drawing or a photo, numbered from left to right. What follows on `each` runs once for every place.",
            inputs=[
                io.Image.Input("picture"),
                io.Combo.Input("find", options=[*_FIND], default="faces"),
                io.String.Input("places", default="", tooltip="Empty: find them. Or the places themselves: [{\"part\": \"face\", \"box\": [0.4, 0.1, 0.6, 0.3]}], shares of the picture from left and top."),
                io.String.Input("face_words", default="", tooltip="What the model is told about every face."),
                io.String.Input("hand_words", default="", tooltip="What the model is told about every hand."),
            ],
            outputs=[
                io.Mask.Output("all", display_name="all places"),
                io.Mask.Output("each", display_name="each place", is_output_list=True),
                io.String.Output("words", display_name="words", is_output_list=True),
                io.BoundingBox.Output("boxes", display_name="boxes"),
            ],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, find: str, places: str, face_words: str, hand_words: str) -> io.NodeOutput:
        height, width = picture.shape[1:3]
        chosen = _chosen(picture, find, places)
        if not chosen:
            raise ValueError(f"No {find} found in this picture.")
        areas = regions(chosen, width, height)
        said = {"face": face_words, "hand": hand_words, "eye": face_words}
        return io.NodeOutput(
            torch.from_numpy(np.any(areas, 0).astype(np.float32))[None],
            [torch.from_numpy(area.astype(np.float32))[None] for area in areas],
            [", ".join(filter(None, (said[place.part].strip().rstrip(","), place.words))) for place in chosen],
            [[_box(place, width, height) for place in chosen]],
        )


def _chosen(picture: torch.Tensor, find: str, given: str) -> list[places.Place]:
    if given.strip():
        return places.read(given)
    return places.of(parts.find(picture[0, ..., :3].float().cpu().numpy(), _FIND[find], network))


def _box(place: places.Place, width: int, height: int) -> dict[str, object]:
    left, top, right, bottom = place.box
    return {"x": round(left * width), "y": round(top * height), "width": round((right - left) * width), "height": round((bottom - top) * height), "label": place.part}


class PutAllBack(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightPutAllBack",
            display_name="Put them all back",
            category="Underlight",
            description="Every piece goes back to where it was cut out, one after the other. Everything else stays.",
            is_input_list=True,
            inputs=[
                io.Image.Input("pieces"),
                cutting.Cut.Input("cuts"),
                io.Int.Input("edge", default=12, min=0, max=256, tooltip="How many pixels the change takes to fade in. The fade lies inside the place."),
                io.Boolean.Input("keep_finer", default=False, optional=True, tooltip="Where the picture is finer than the piece, it stays: paper, strokes and freckles in a place that was large and clear already."),
            ],
            outputs=[io.Image.Output("picture", display_name="picture"), cutting.Cut.Output("cut", display_name="cut")],
        )

    @classmethod
    def execute(cls, pieces: list[torch.Tensor], cuts: list[cutting.CutOut], edge: list[int], keep_finer: list[bool] | None = None) -> io.NodeOutput:
        whole = replace(cuts[0], area=np.any([cut.area for cut in cuts], 0))
        picture = whole.picture
        for piece, cut in zip(pieces, cuts, strict=True):
            if keep_finer and keep_finer[0]:
                piece = _where_it_gains(piece, cut)
            picture = cutting.PutBack.execute(piece[:1], replace(cut, picture=picture), edge[0], True).args[0]
        told = {"text": "finish.done_one"} if len(cuts) == 1 else {"text": "finish.done", "count": len(cuts)}
        return io.NodeOutput(picture, whole, ui={"underlight_facts": [{"moved": told}]})


def _where_it_gains(piece: torch.Tensor, cut: cutting.CutOut) -> torch.Tensor:
    """The piece at its size in the picture, with the picture's own pixels where those are finer."""
    from .keeping import finer

    rows, columns = cut.box.rows
    drawn = cutting.sized(piece[:1, ..., :3], cut.box.width, cut.box.height).float().cpu()
    old = cut.picture[:1, rows, columns, :3].float().cpu()
    size = max(int(np.ptp(np.flatnonzero(cut.area.any(axis)))) + 1 for axis in (0, 1))
    stays = torch.from_numpy(finer(old[0].numpy(), drawn[0].numpy(), size).astype(np.float32))[None, ..., None]
    return (drawn + (old - drawn) * stays).to(piece)


class Detail(io.ComfyNode):
    """SeedVR2 in overlapping tiles, after comfyui-moss-sr."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightDetail",
            display_name="Sharpen in tiles",
            category="Underlight",
            description="Gives an enlarged picture back what enlarging leaves soft. SeedVR2 works tile by tile, so 4K fits a small card and no seam shows.",
            inputs=[
                io.Image.Input("picture"), io.Model.Input("model"), io.Vae.Input("vae"),
                io.Int.Input("seed", default=0, min=0, max=2**53 - 1),
                io.Int.Input("tile", default=0, min=0, max=4096, step=64, tooltip="0 is what this graphics card can hold: 1536, or 1024 below 10 GB. Smaller tiles need less memory and take longer."),
                io.Float.Input("prepass", default=0.0, min=0.0, max=1.0, step=0.05, tooltip="Half: a first round at half the size, for eyes and lashes in photos. It counts from 2048 pixels on."),
            ],
            outputs=[io.Image.Output("result", display_name="picture")],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, model, vae, seed: int, tile: int, prepass: float) -> io.NodeOutput:
        import comfy.model_management
        import comfy.utils

        from .sr import seedvr2_tiled as tiled

        tile = max(tile, 512) if tile else 1536 if comfy.model_management.get_total_memory() > _SMALL_CARD else 1024
        one = tiled.make_comfy_seedvr2_tile_runner(model, vae)
        height, width = (side + side % 2 for side in picture.shape[1:3])
        overlap = min(256, tile // 4)
        tiles = len(tiled.compute_tile_coords(height, tile, overlap)) * len(tiled.compute_tile_coords(width, tile, overlap)) + (prepass > 0 and max(height, width) > 2048)
        bar = comfy.utils.ProgressBar(tiles * len(picture))

        def run(part: torch.Tensor, its_seed: int) -> torch.Tensor:
            done = one(part, its_seed)
            bar.update(1)
            return done

        return io.NodeOutput(tiled.tiled_seedvr2_upscale_bhwc(picture, run, seed=seed, tile_size=tile, overlap=overlap, prepass_2k_mix=prepass))


class ToSize(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightToSize",
            display_name="Bring to size",
            category="Underlight",
            description="So many times the size of the original, whatever size the picture has now.",
            inputs=[
                io.Image.Input("picture"), io.Image.Input("original"),
                io.Float.Input("scale", default=4.0, min=1.0, max=4.0, step=0.5),
            ],
            outputs=[io.Image.Output("result", display_name="picture")],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, original: torch.Tensor, scale: float) -> io.NodeOutput:
        height, width = (round(side * scale) for side in original.shape[1:3])
        if picture.shape[1:3] == (height, width):
            return io.NodeOutput(picture[..., :3])
        # ComfyUI's own Lanczos goes through eight bits
        sized = torch.nn.functional.interpolate(picture[..., :3].movedim(-1, 1).float(), size=(height, width), mode="bicubic", antialias=True)
        return io.NodeOutput(sized.movedim(1, -1).clamp(0, 1))


class KeepLarger(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepLarger",
            display_name="Save, with its transparency",
            category="Underlight",
            description="Saves the enlarged picture with the transparency, the 16 bits and the colour profile of the original file.",
            inputs=[io.Image.Input("picture"), io.Image.Input("original"), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, original: torch.Tensor, filename_prefix: str) -> io.NodeOutput:
        file = _file(cls.hidden, "original")
        before = pixels.read(file) if file else None
        colours = picture[0, ..., :3].float().cpu().numpy()
        folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), colours.shape[1], colours.shape[0])
        saved = f"{name}_{count:05}_.png"
        pixels.write(Path(folder) / saved, replace(larger(before, colours), texts=_texts(cls.hidden)))
        return io.NodeOutput(ui=ui.SavedImages([ui.SavedResult(saved, subfolder, io.FolderType.output)]))


def _file(hidden: io.HiddenHolder, port: str) -> Path | None:
    """The file behind a picture, if it comes straight from a loader."""
    prompt = hidden.prompt or {}
    source = prompt.get(hidden.unique_id, {}).get("inputs", {}).get(port)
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
