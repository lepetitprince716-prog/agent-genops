from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui

from ..circle import pixels
from ..hub import places
from . import compositions
from .faces import voices
from .scene import flat_figure
from .setting import Letters, canvas_of, laid, letters_of, propose

_LOADERS = ("LoadImage", "LoadImageOutput")
_AUTO = "auto"


@dataclass(frozen=True)
class Set:
    """Posters with their letters cut out, and the file the picture came from, if it came straight from one."""

    posters: tuple[tuple[dict[str, Any], tuple[Letters, ...]], ...]
    picture: np.ndarray
    file: Path | None


SetType = io.Custom("UNDERLIGHT_LETTERS")


class SetLetters(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLetters",
            display_name="Letter it",
            category="Underlight",
            description="Sets words on the picture with real type, beside what the picture is about. The first line is the largest.",
            inputs=[
                io.Image.Input("picture"),
                io.String.Input("words", multiline=True, tooltip="One line each. The first is the title. Lines may start with title:, line:, when:, where: or by:."),
                io.Combo.Input("look", options=[_AUTO, *compositions.LOOKS], default=_AUTO),
                io.Combo.Input("voice", options=[_AUTO, *(name for name, voice in voices().items() if "mood" in voice)], default=_AUTO),
                io.String.Input("poster", default="", advanced=True, tooltip="Where every line stands. It is written by the desk and holds as long as the words stay the same."),
            ],
            outputs=[io.Image.Output("result", display_name="picture", is_output_list=True), SetType.Output("letters", display_name="letters")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, words: str, look: str, voice: str, poster: str) -> io.NodeOutput:
        colours = picture[0, ..., :3].float().cpu().numpy()
        fonts = places.inside().data / "fonts"
        shown = _wanted(colours, words, "" if look == _AUTO else look, "" if voice == _AUTO else voice, poster, fonts)
        figure = flat_figure(colours) if any(block.get("behind") for one in shown for block in one["blocks"]) else None
        posters = tuple((one, tuple(found)) for one, found in zip(shown, letters_of(shown, fonts, colours.shape[1] / 1000, figure=figure)))
        plain = np.rint(np.clip(colours, 0, 1) * 255).astype(np.uint8)
        made = [torch.from_numpy(laid(plain, one, found)).float().div_(255)[None] for one, found in posters]
        return io.NodeOutput(made, Set(posters, plain, _file(cls.hidden)))


def _wanted(colours: np.ndarray, words: str, look: str, voice: str, poster: str, fonts: Path) -> list[dict[str, Any]]:
    kept = json.loads(poster) if poster.strip() else {}
    shown = compositions.read(kept.get("shown", []))
    fits = [one for one in shown if look in ("", one["look"]) and voice in ("", one["voice"])]
    if kept.get("words") == words and fits:
        return fits
    if len(shown) == 1:
        look, voice = look or shown[0]["look"], voice or shown[0]["voice"]
    found = propose(colours, words, fonts, look=look, voice=voice, count=max(1, len(shown)))
    if not found:
        raise ValueError("There is no title, or it is too long for this picture. Write the title in the first line and keep it short.")
    return compositions.read(found)


class KeepLetters(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepLetters",
            display_name="Save, the rest untouched",
            category="Underlight",
            description="Puts the letters into the original file's own pixels. Everything else keeps its bytes, its 16 bits and its colour profile.",
            inputs=[SetType.Input("letters"), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, letters: Set, filename_prefix: str) -> io.NodeOutput:
        original = pixels.read(letters.file) if letters.file else None
        if original is None or original.size != (letters.picture.shape[1], letters.picture.shape[0]):
            original = pixels.Pixels(letters.picture)
        original = replace(original, texts=_texts(cls.hidden))
        saved = []
        for composition, found in letters.posters:
            made = lettered(original, composition, found)
            folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), *made.size)
            file = f"{name}_{count:05}_.png"
            pixels.write(Path(folder) / file, made)
            saved.append(ui.SavedResult(file, subfolder, io.FolderType.output))
        return io.NodeOutput(ui=ui.SavedImages(saved))


def lettered(original: pixels.Pixels, composition: dict[str, Any], found: tuple[Letters, ...]) -> pixels.Pixels:
    width, height = original.size
    wide, high = canvas_of(composition, width, height)
    if (wide, high) != (width, height):
        values = original.values if original.values.shape[2] >= 3 else np.repeat(original.values[..., :1], 3, 2)
        whole = np.full((high, wide, values.shape[2]), original.most, values.dtype)
        whole[..., :3] = np.rint(np.array(_rgb(composition["paper"])) * original.most)
        left, top = (round(side * width / 1000) for side in composition["at"])
        whole[top:top + height, left:left + width] = values
        original = replace(original, values=whole)
    for one in found:
        left, top, right, bottom = max(one.x, 0), max(one.y, 0), min(one.x + one.cover.shape[1], wide), min(one.y + one.cover.shape[0], high)
        if right <= left or bottom <= top:
            continue
        cover = one.cover[top - one.y:bottom - one.y, left - one.x:right - one.x, None].astype(np.float32) / 255
        colours = replace(original, values=original.values[top:bottom, left:right]).shares()
        colours += (np.array(_rgb(one.ink), np.float32) - colours) * cover
        original = original.with_change(cover[..., 0] > 0, colours, (left, top))
    return original


def _rgb(colour: str) -> list[float]:
    return [int(colour[at:at + 2], 16) / 255 for at in (1, 3, 5)]


def _file(hidden: io.HiddenHolder) -> Path | None:
    """The file behind the picture, if it comes straight from a loader. ComfyUI hands on colours only, not where they are from."""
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
