from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import BinaryIO

import folder_paths
import numpy as np
import torch
from comfy_api.latest import InputImpl, io, ui
from PIL import Image

from ..circle import file_of, pixels, texts_of
from ..hub import pictures
from . import clip, cube, numbers, place
from .work import Grade

GradeType = io.Custom("UNDERLIGHT_GRADE")
_FINER = 4
"""For a clip that is written once more right after."""


@dataclass(frozen=True)
class Set:
    """What was set, where it goes, and the file the picture came from, if it came straight from one."""

    grade: Grade
    shares: np.ndarray | None
    file: Path | None

    def share(self, size: tuple[int, int]) -> np.ndarray | None:
        return None if self.shares is None else place.on(size, self.shares)


class GradeColours(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightGrade",
            display_name="Grade the colours",
            category="Underlight",
            description="Light and colour of a picture, in a space where equal steps look equal. With everything at 0 nothing changes. A .cube from elsewhere can lie on top.",
            inputs=[
                io.Image.Input("picture"), *_rulers(), *_table(),
                io.String.Input("place", default="", tooltip="A picture in the input folder whose see-through part is a circled place. Empty for the whole picture."),
                io.Boolean.Input("only_there", default=False, tooltip="Only the circled place changes. Off: only the circled place stays."),
                io.Mask.Input("mask", optional=True, tooltip="Instead of a circled place."),
            ],
            outputs=[io.Image.Output("result", display_name="graded picture"), GradeType.Output("grade", display_name="grade")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
        )

    @classmethod
    def validate_inputs(cls, cube: str = "", place: str = "") -> bool | str:
        return _lacks(cube) or _lacks(place) or True

    @classmethod
    def fingerprint_inputs(cls, cube: str = "", place: str = "", **values: object) -> list[object]:
        return [name and Path(folder_paths.get_annotated_filepath(name)).stat().st_mtime_ns for name in (cube, place)]

    @classmethod
    def execute(cls, picture: torch.Tensor, cube: str, cube_amount: float, place: str, only_there: bool, mask: torch.Tensor | None = None, **values: float) -> io.NodeOutput:
        grade = _grade(values, cube, cube_amount)
        original = picture[..., :3].float().cpu().numpy()
        where = Set(grade, _shares(original[0], place, mask, only_there), file_of(cls.hidden))
        size = original.shape[2], original.shape[1]
        made = original if grade.rests else np.stack([grade.on(one, where.share(size)) for one in original])
        return io.NodeOutput(torch.from_numpy(np.ascontiguousarray(made)), where)


class KeepGrade(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepGrade",
            display_name="Save, in the picture's own bits",
            category="Underlight",
            description="Puts the colours into the original file's own pixels: 8 or 16 bits, transparency and colour profile stay. When nothing was changed, the file itself is copied.",
            inputs=[io.Image.Input("picture"), GradeType.Input("grade"), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, grade: Set, filename_prefix: str) -> io.NodeOutput:
        shown = picture[0, ..., :3].float().cpu().numpy()
        size = shown.shape[1], shown.shape[0]
        original = pixels.read(grade.file) if grade.file else None
        ours = original is not None and original.size == size
        folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), *size)
        file = f"{name}_{count:05}_{grade.file.suffix.lower() if ours and grade.grade.rests else '.png'}"
        if ours and grade.grade.rests:
            shutil.copyfile(grade.file, Path(folder) / file)
        else:
            made = grade.grade.on_pixels(original, grade.share(size)) if ours else pixels.Pixels((shown * 255).round().clip(0, 255).astype(np.uint8))
            pixels.write(Path(folder) / file, replace(made, texts=texts_of(cls.hidden)))
        return io.NodeOutput(ui=ui.SavedImages([ui.SavedResult(file, subfolder, io.FolderType.output)]))


class GradeClip(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightGradeClip",
            display_name="Grade a clip",
            category="Underlight/moving",
            description="The colours of a whole clip, by the same rule as a picture. Every frame stays at its moment, and the sound is copied as it is.",
            inputs=[io.Video.Input("video"), *_rulers(), *_table(), io.String.Input("filename_prefix", default="underlight/clip")],
            outputs=[io.Video.Output("result", display_name="graded clip")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def validate_inputs(cls, cube: str = "") -> bool | str:
        return _lacks(cube) or True

    @classmethod
    def execute(cls, video: io.Video.Type, cube: str, cube_amount: float, filename_prefix: str, **values: float) -> io.NodeOutput:
        from comfy.utils import ProgressBar

        with tempfile.TemporaryDirectory() as own:
            source = _source(video, Path(own))
            width, height = video.get_dimensions()
            folder, name, number, inside, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), width, height)
            cover, film, bar = f"{name}_{number:05}_.png", f"{name}_{number:05}_.mp4", ProgressBar(1)
            done = clip.graded(source, Path(folder) / film, _grade(values, cube, cube_amount), texts_of(cls.hidden), bar.update_absolute)
        Image.fromarray(done.cover).save(Path(folder) / cover, pnginfo=ui.ImageSaveHelper._create_png_metadata(cls), compress_level=4)
        return io.NodeOutput(InputImpl.VideoFromFile(str(Path(folder) / film)), ui={
            "images": [{"filename": film, "subfolder": inside, "type": "output"}], "animated": (True,), "cover": [{"filename": cover, "subfolder": inside, "type": "output"}],
            "underlight_facts": [{"frames": done.frames, "rate": done.rate}],
        })


def _rulers() -> list[io.Float.Input]:
    said = {
        "exposure": "In stops: 1 is twice the light.", "contrast": "Below 0 it fades like paper in the sun.", "warmth": "-1 is cold, 1 is warm. White takes the colour of the light.",
        "tint": "-1 is green, 1 is pink.", "saturation": "-1 is without colour. Above 0, colours that are strong already move less.",
        "hue": "Which way, in degrees: 30 red, 80 amber, 140 green, 200 teal, 260 blue, 320 purple.", "strength": "How much of that colour these tones take on.",
    }
    return [
        io.Float.Input(name, default=0.0, min=low, max=high, step=1.0 if name.endswith("_hue") else 0.01, display_mode=io.NumberDisplay.slider, tooltip=said.get(name) or said[name.rpartition("_")[2]],
            display_name=name.replace("_hue", ": which colour").replace("_strength", ": how much"), advanced="_" in name)
        for name, (low, high) in numbers.LIMITS.items()
    ]


def _table() -> list[io.Input]:
    return [
        io.String.Input("cube", default="", advanced=True, tooltip="A .cube file in the input folder. Empty for none."),
        io.Float.Input("cube_amount", display_name="how much of the cube", advanced=True, default=1.0, min=0.0, max=1.0, step=0.01, display_mode=io.NumberDisplay.slider),
    ]


def _lacks(name: str) -> str:
    return f"There is no file {name} in the input folder." if name and not folder_paths.exists_annotated_filepath(name) else ""


def _grade(values: dict[str, float], name: str, amount: float) -> Grade:
    try:
        table = cube.read(cube.opened(Path(folder_paths.get_annotated_filepath(name)))) if name else None
    except cube.NotACube as error:
        raise type(error)(name) from None
    return Grade(numbers.read(values), table, amount)


def _source(video: io.Video.Type, folder: Path) -> str | BinaryIO:
    """The clip's own file, while all of it is meant. A cut in time or in size is only noted beside that file, and pictures laid into a clip have none: ComfyUI writes these down first."""
    if isinstance(video, InputImpl.VideoFromFile):
        # ComfyUI's trim and size helpers may open this file themselves.
        with pictures.opened_media(video.get_stream_source()) as opened:
            whole = opened.streams.video[0].width, opened.streams.video[0].height
        if not any(video.get_active_trim_window()) and whole == video.get_dimensions():
            return video.get_stream_source()
    video.save_to(str(folder / "clip.mp4"), crf=_FINER)
    return str(folder / "clip.mp4")


def _shares(picture: np.ndarray, name: str, mask: torch.Tensor | None, only_there: bool) -> np.ndarray | None:
    if mask is not None:
        return place.share(mask.reshape(-1, *mask.shape[-2:])[0].cpu().numpy() > 0.5, picture, only_there)
    if not name:
        return None
    with Image.open(folder_paths.get_annotated_filepath(name)) as opened:
        marked = np.asarray(opened.convert("RGBA").getchannel("A")) < 128
    return place.share(marked, picture, only_there)
