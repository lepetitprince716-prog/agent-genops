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
from ..hub import places, texts
from ..layers import flatten, write_psd
from . import parting, pile, stack, store, things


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
    language: str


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
                io.Combo.Input("language", options=[*texts.LANGUAGES], default="en", tooltip="The language of the names nobody gave."),
            ],
            outputs=[ApartType.Output("apart", display_name="layers")],
        )

    @classmethod
    def execute(cls, picture: list[torch.Tensor], found: list[Seen], network: list, behind: list[torch.Tensor], language: list[str]) -> io.NodeOutput:
        seen = found[0]
        colours = _colours(picture[0], seen.file)
        ground, sheets = parting.laid(colours, seen.found, seen.holes, [one[0, ..., :3].float().cpu().numpy() for one in behind], _network(network[0]))
        names = _names([one.thing.name for one in seen.found], texts.say(language[0], "apart.thing"))
        return io.NodeOutput(Apart(ground, [(texts.say(language[0], "apart.ground"), ground), *zip(names[::-1], sheets[::-1])], seen.file, language[0]))


class KeepLayers(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeepLayers",
            display_name="Save the layers",
            category="Underlight",
            description="Writes the picture as it was, and beside it a PSD file with every layer under its name.",
            inputs=[io.Image.Input("picture"), ApartType.Input("apart"), io.String.Input("lit", default="", tooltip="The same picture after a lamp was set, as a file. Its light and shade become two layers above the others."), io.String.Input("filename_prefix", default="underlight/sheet")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, apart: Apart, lit: str, filename_prefix: str) -> io.NodeOutput:
        own = pixels.read(apart.file) if apart.file else pixels.Pixels(_bytes(picture[0, ..., :3].float().cpu().numpy()))
        shown = pixels.read(_mark(lit)) if lit else own
        width, height = own.size
        plain, layers = _bytes(own.shares()), [(name, pile.whole(values)) for name, values in apart.layers]
        if (clear := _clear(own)) is not None:
            layers = [*zip([name for name, _ in layers], stack.see_through(plain, clear, [values for _, values in layers]))]
        nodes = pile.piled(plain, layers, _drawn_from(apart.file), _bytes(shown.shares()) if lit else None, _named(apart.language))
        seen = _bytes(flatten(nodes, (width, height)))
        if clear is not None and not np.array_equal(seen[..., 3], clear) or (seen[..., :3] != _bytes(shown.shares()))[clear > 0 if clear is not None else ...].any():
            raise RuntimeError("the layers together are not the picture")
        folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), width, height)
        file = f"{name}_{count:05}_"
        pixels.write(Path(folder) / f"{file}.png", pixels.replace(shown, texts=texts_of(cls.hidden)))
        write_psd(Path(folder) / f"{file}.psd", (width, height), nodes, dpi=own.dots[0] if own.dots else 72, icc=shown.profile or None)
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


def _named(language: str) -> pile.Names:
    return pile.Names(*(texts.say(language, f"apart.{name}") for name in ("lines", "colour", "shade", "light")))


def _drawn_from(file: Path | None) -> pile.Drawn | None:
    """The colours and the lines of a picture that was coloured on a drawing here."""
    from ..drawings import files, kept
    from ..drawings.laid import Laid

    if not file or not kept.there(file) or not files.clear_beside(file).is_file():
        return None
    drawing = files.drawing(file)
    laid = Laid(drawing, *kept.read(file))
    return pile.Drawn(laid.layers()["Flats"], drawing.marks)


def _clear(own: pixels.Pixels) -> np.ndarray | None:
    values = own.values
    if values.shape[2] not in (2, 4) or (values[..., -1] == own.most).all():
        return None
    return np.rint(values[..., -1] / own.most * 255).astype(np.uint8)


def _bytes(shares: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(shares, 0, 1) * 255).astype(np.uint8)


def _mark(name: str) -> Path:
    return Path(folder_paths.get_annotated_filepath(name))


def _drawn(file: Path) -> np.ndarray:
    """A mark is where the file is see-through, as ComfyUI's own mask editor writes it."""
    return pixels.read(file).values[..., -1] < 128


