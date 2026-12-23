from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui

from ..circle import pixels
from ..circle.origin import file_of, texts_of
from ..hub import places
from ..layers import Layer, write_psd
from . import edges, parting, stack, store, things


@dataclass(frozen=True)
class Seen:
    """The things of a picture from the front to the back, and the file it came from, if it came straight from one."""

    found: list[things.Found]
    holes: list[np.ndarray]
    file: Path | None


@dataclass(frozen=True)
class Apart:
    """The ground and what lies on it, from the back to the front."""

    ground: np.ndarray
    layers: list[tuple[str, np.ndarray]]
    file: Path | None


SeenType = io.Custom("UNDERLIGHT_THINGS")
ApartType = io.Custom("UNDERLIGHT_APART")


class FindThings(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightFindThings",
            display_name="Find the things",
            category="Underlight",
            description="Finds what lies in a picture, from the front to the back. What follows on `place` runs once for every thing.",
            inputs=[
                io.Image.Input("picture"),
                io.BackgroundRemoval.Input("network", lazy=True),
                io.Custom("DA3_GEOMETRY").Input("depth", lazy=True, optional=True, tooltip="Tells what stands before what."),
                io.String.Input("things", default="", multiline=True, tooltip='Empty: what stands out by itself. Or the things: [{"name": "the cat", "box": [0.4, 0.1, 0.6, 0.3]}], shares of the picture from left and top.'),
            ],
            outputs=[SeenType.Output("found", display_name="things"), io.Mask.Output("place", display_name="place", is_output_list=True)],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
            is_output_node=True,
        )

    @classmethod
    def check_lazy_status(cls, picture: torch.Tensor, things: str, network=None, depth=None) -> list[str]:
        if cls._kept(cls._key(things)) is not None:
            return []
        wired = (cls.hidden.prompt or {}).get(cls.hidden.unique_id, {}).get("inputs", {})
        return [name for name, given in (("network", network), ("depth", depth)) if given is None and isinstance(wired.get(name), list)]

    @classmethod
    def execute(cls, picture: torch.Tensor, things: str, network=None, depth=None) -> io.NodeOutput:
        key = cls._key(things)
        found = cls._kept(key)
        colours = picture[0, ..., :3].float().cpu().numpy()
        if found is None:
            found = _found(colours, things, network, depth)
            if key:
                store.write(places.inside().data, key, found)
        if not found:
            raise ValueError("Nothing stands out in this picture.")
        holes = _holes(found)
        return io.NodeOutput(Seen(found, holes, file_of(cls.hidden)), [torch.from_numpy(hole.astype(np.float32))[None] for hole in holes])

    @classmethod
    def _key(cls, given: str) -> str:
        file = file_of(cls.hidden)
        return store.key_of(file, given, [_mark(one.mark) for one in things.read(given) if one.mark]) if file else ""

    @classmethod
    def _kept(cls, key: str) -> list[things.Found] | None:
        return store.read(places.inside().data, key) if key else None


class LayApart(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightLayApart",
            display_name="Lay them apart",
            category="Underlight",
            description="Lifts every thing off the picture that was painted in behind it. Laid on each other again, the layers are the same picture.",
            is_input_list=True,
            inputs=[
                io.Image.Input("picture"), SeenType.Input("found"), io.BackgroundRemoval.Input("network"),
                io.Image.Input("behind", tooltip="The picture without each thing, in the order of the things."),
                io.String.Input("ground_name", default="Background"), io.String.Input("thing_name", default="Layer"),
            ],
            outputs=[ApartType.Output("apart", display_name="layers")],
        )

    @classmethod
    def execute(cls, picture: list[torch.Tensor], found: list[Seen], network: list, behind: list[torch.Tensor], ground_name: list[str], thing_name: list[str]) -> io.NodeOutput:
        seen = found[0]
        colours = _colours(picture[0], seen.file)
        height, width = colours.shape[:2]
        look = _network(network[0])
        rest, lifted = colours, []
        for number, (one, hole, filled) in enumerate(zip(seen.found, seen.holes, behind, strict=True)):
            cover = one.cover
            if number and (hidden := hole & np.any([other.cover > 0.5 for other in seen.found[:number]], 0)).any():
                cover = parting.whole(rest, cover, hidden, look)
            painted = np.where(hole[..., None], filled[0, ..., :3].float().cpu().numpy(), rest)
            ink, share, rest = parting.lifted(rest, painted, cover, hole)
            lifted.append((ink, share))
        bytes_ = np.rint(colours * 255).astype(np.uint8)
        ground, sheets = stack.exact(bytes_, rest, lifted[::-1])
        names = _names([one.thing.name for one in seen.found], thing_name[0])[::-1]
        return io.NodeOutput(Apart(ground, [(ground_name[0], ground), *zip(names, sheets)], seen.file))


class KeepLayers(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepLayers",
            display_name="Save the layers",
            category="Underlight",
            description="Writes the picture as it was, and beside it a PSD file with every layer under its name.",
            inputs=[io.Image.Input("picture"), ApartType.Input("apart"), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, apart: Apart, filename_prefix: str) -> io.NodeOutput:
        original = pixels.read(apart.file) if apart.file else pixels.Pixels(np.rint(picture[0, ..., :3].float().cpu().numpy() * 255).astype(np.uint8))
        width, height = original.size
        folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), width, height)
        file = f"{name}_{count:05}_"
        pixels.write(Path(folder) / f"{file}.png", pixels.replace(original, texts=texts_of(cls.hidden)))
        layers = [Layer(called, *_trimmed(values)) for called, values in apart.layers]
        write_psd(Path(folder) / f"{file}.psd", (width, height), layers, dpi=original.dots[0] if original.dots else 72, icc=original.profile or None)
        told = {"filename": f"{file}.psd", "subfolder": subfolder, "type": "output"}
        return io.NodeOutput(ui={"images": [ui.SavedResult(f"{file}.png", subfolder, io.FolderType.output)], "layers": [told]})


def _found(colours: np.ndarray, given: str, network, depth) -> list[things.Found]:
    wanted = [(one, _drawn(_mark(one.mark)) if one.mark else None) for one in things.read(given)]
    return things.find(colours, wanted, _network(network), depth["depth"][0].float().cpu().numpy() if depth else None)


def _network(network):
    def look(piece: np.ndarray) -> np.ndarray:
        return network.encode_image(torch.from_numpy(np.ascontiguousarray(piece))[None])[0].float().cpu().numpy()

    return look


def _holes(found: list[things.Found]) -> list[np.ndarray]:
    return things.holes(found, parting.hole)


def _colours(picture: torch.Tensor, file: Path | None) -> np.ndarray:
    return pixels.read(file).shares() if file else picture[0, ..., :3].float().cpu().numpy()


def _names(given: list[str], thing: str) -> list[str]:
    """Every layer has a name, and no two have the same."""
    result: list[str] = []
    for number, name in enumerate(given, 1):
        name = name or f"{thing} {number}"
        same = sum(one == name or one.startswith(f"{name} ") for one in result)
        result.append(f"{name} {same + 1}" if same else name)
    return result


def _trimmed(values: np.ndarray) -> tuple[np.ndarray, int, int]:
    if values.shape[2] == 3:
        return np.dstack([values, np.full(values.shape[:2], 255, np.uint8)]), 0, 0
    shown = values[..., 3] > 0
    if not shown.any():
        return values[:1, :1], 0, 0
    rows, columns = np.flatnonzero(shown.any(1)), np.flatnonzero(shown.any(0))
    return values[rows[0] : rows[-1] + 1, columns[0] : columns[-1] + 1], int(columns[0]), int(rows[0])


def _mark(name: str) -> Path:
    return Path(folder_paths.get_annotated_filepath(name))


def _drawn(file: Path) -> np.ndarray:
    """A mark is where the file is see-through, as ComfyUI's own mask editor writes it."""
    return pixels.read(file).values[..., -1] < 128


