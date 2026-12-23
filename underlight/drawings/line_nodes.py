from __future__ import annotations

import json
from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui
from PIL import Image

from . import files, strokes_svg

DrawingType = io.Custom("UNDERLIGHT_DRAWING")
_LOADERS = ("LoadImage", "LoadImageOutput")


class TakeDrawing(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightTakeDrawing",
            display_name="Take the drawing off its paper",
            category="Underlight",
            description="Lifts the marks as they are: pencil stays pencil and blue stays blue. A picture that is no drawing on paper is traced.",
            inputs=[
                io.Image.Input("picture"),
                io.Combo.Input("marks", options=["own", "ink"], default="own", tooltip="own: every mark as it was drawn. ink: clean lines drawn after them."),
                io.Float.Input("megapixels", default=1.0, min=0.25, max=4.0, step=0.05, tooltip="The size in which a model gets the lines."),
            ],
            outputs=[
                DrawingType.Output("drawing", display_name="drawing"), io.Image.Output("lines", display_name="lines"),
                io.Int.Output("width", display_name="width"), io.Int.Output("height", display_name="height"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, marks: str, megapixels: float) -> io.NodeOutput:
        path = _file(cls.hidden) or _written(picture)
        drawn = (files.drawing(path) if marks == "own" else None) or files.inked(path, "drawn", 0.5, 0.5)
        width, height = drawn.size
        share = (megapixels * 1024 * 1024 / (width * height)) ** 0.5
        width, height = (max(256, round(side * share / 16) * 16) for side in (width, height))
        lines = Image.fromarray(np.rint(drawn.on_white * 255).astype(np.uint8)).convert("L").resize((width, height), Image.Resampling.LANCZOS)
        shown = torch.from_numpy(np.asarray(lines, np.float32) / 255)[None, ..., None].expand(-1, -1, -1, 3).clone()
        return io.NodeOutput(drawn, shown, width, height)


class PictureToLines(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLines",
            display_name="Picture to lines",
            category="Underlight",
            description="Clean ink after a picture. Runs on the processor, without a model.",
            inputs=[
                io.Image.Input("picture"),
                io.Combo.Input("kind", options=["drawn", "photo", "manga"], default="drawn"),
                io.Float.Input("detail", default=0.5, min=0, max=1, step=0.05, tooltip="0 keeps only the main lines."),
                io.Float.Input("weight", default=0.5, min=0, max=1, step=0.05, tooltip="How thick and dark the lines are."),
            ],
            outputs=[DrawingType.Output("drawing", display_name="drawing")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, kind: str, detail: float, weight: float) -> io.NodeOutput:
        return io.NodeOutput(files.inked(_file(cls.hidden) or _written(picture), kind, detail, weight))


class ForLines(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightForLines",
            display_name="Picture for the line drawing",
            category="Underlight",
            description="Brings a picture to a size the model likes and says how much of it becomes a line.",
            inputs=[
                io.Image.Input("picture"),
                io.Float.Input("detail", default=0.5, min=0, max=1, step=0.05, tooltip="0 draws only the large outlines, 1 every small thing."),
            ],
            outputs=[io.Image.Output("piece", display_name="picture"), io.String.Output("words", display_name="words")],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, detail: float) -> io.NodeOutput:
        from .redrawn import asked, model_size

        width, height = model_size(picture.shape[2], picture.shape[1])
        piece = torch.nn.functional.interpolate(picture[:1, ..., :3].movedim(-1, 1).float(), size=(height, width), mode="bicubic", antialias=True)
        return io.NodeOutput(piece.movedim(1, -1).clamp(0, 1), asked(detail))


class LinesOver(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLinesOver",
            display_name="Only the ink, over the picture",
            category="Underlight",
            description="Takes paper and grey from the line drawing a model made after a picture, and lays the lines where they belong in that picture, in its size.",
            inputs=[
                io.Image.Input("drawn"), io.Image.Input("picture"),
                io.Float.Input("weight", default=0.5, min=0, max=1, step=0.05, tooltip="How thick the lines are. 0.5 leaves them as they were drawn."),
            ],
            outputs=[DrawingType.Output("drawing", display_name="drawing")],
        )

    @classmethod
    def execute(cls, drawn: torch.Tensor, picture: torch.Tensor, weight: float) -> io.NodeOutput:
        from .redrawn import ink_over

        before, after = (one[0, ..., :3].float().cpu().numpy() for one in (picture, drawn))
        return io.NodeOutput(files.in_ink(ink_over(before, after), weight))


class SaveLines(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightSaveLines",
            display_name="Save lines",
            category="Underlight",
            description="On white paper, see-through, and as strokes for a vector program.",
            inputs=[DrawingType.Input("drawing"), io.Boolean.Input("strokes", default=True), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, drawing: files.Drawing, strokes: bool, filename_prefix: str) -> io.NodeOutput:
        path, subfolder = place(filename_prefix, drawing.size)
        files.keep(path, drawing, texts(cls.hidden))
        made = [path, files.clear_beside(path)]
        if strokes:
            path.with_suffix(".svg").write_text(strokes_svg.svg(drawing.marks[..., 3]), encoding="utf-8")
            made.append(path.with_suffix(".svg"))
        return io.NodeOutput(ui=ui.SavedImages([ui.SavedResult(file.name, subfolder, io.FolderType.output) for file in made]))


def place(prefix: str, size: tuple[int, int]) -> tuple[Path, str]:
    folder, name, count, subfolder, _ = folder_paths.get_save_image_path(prefix, folder_paths.get_output_directory(), *size)
    return Path(folder) / f"{name}_{count:05}_.png", subfolder


def texts(hidden: io.HiddenHolder) -> dict[str, str]:
    from comfy.cli_args import args

    if args.disable_metadata:
        return {}
    return {name: json.dumps(value) for name, value in {"prompt": hidden.prompt, **(hidden.extra_pnginfo or {})}.items() if value}


def _file(hidden: io.HiddenHolder) -> Path | None:
    """The file behind the picture, if it comes straight from a loader. It has bits and marks that ComfyUI's picture has not."""
    prompt = hidden.prompt or {}
    source = prompt.get(hidden.unique_id, {}).get("inputs", {}).get("picture")
    node = prompt.get(source[0], {}) if isinstance(source, list) else {}
    name = node.get("inputs", {}).get("image")
    if node.get("class_type") not in _LOADERS or not isinstance(name, str):
        return None
    return Path(folder_paths.get_annotated_filepath(name, folder_paths.get_output_directory() if node["class_type"] == "LoadImageOutput" else None))


def _written(picture: torch.Tensor) -> Path:
    import hashlib

    values = (picture[0, ..., :3].float().cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)
    path = Path(folder_paths.get_temp_directory()) / f"underlight-{hashlib.sha256(values.tobytes()).hexdigest()[:20]}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        Image.fromarray(values).save(path)
    return path
