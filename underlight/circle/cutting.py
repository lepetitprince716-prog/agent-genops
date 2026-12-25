from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy_api.latest import io, ui

from . import area as places
from . import meeting, pixels, reach, ring
from .origin import file_of, texts_of

_EDGE = 12
_SEEN = 4


@dataclass(frozen=True)
class CutOut:
    """What the way back needs: the whole picture, the marked area, what was marked out of it, where the cut-out lay, and the file it all came from.
    `old` is where the picture of the file lies when the paper is larger than it. `outlined` is the place in the size of the cut-out, when a line was drawn around it."""

    picture: torch.Tensor
    area: np.ndarray
    kept: np.ndarray
    box: places.Box
    file: Path | None
    old: places.Box | None = None
    outlined: np.ndarray | None = None


Cut = io.Custom("UNDERLIGHT_CUT")


class CutOutPlace(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightCutOut",
            display_name="Cut out the marked place",
            category="Underlight",
            inputs=[
                io.Image.Input("picture"),
                io.Mask.Input("mark"),
                io.Float.Input("around", default=2.0, min=1.0, max=8.0, step=0.1, tooltip="How much of the picture the model sees: 1 is the marked place alone, 2 is twice as wide and high."),
                io.Float.Input("megapixels", default=1.0, min=0.25, max=4.0, step=0.05, tooltip="The size this model draws best."),
                io.Boolean.Input("outline", default=False, optional=True, tooltip="Draws a magenta line around the marked place, for a model that is told in words what to do there. The line never comes into the finished picture."),
            ],
            outputs=[io.Image.Output("piece", display_name="piece"), io.Mask.Output("place", display_name="place"), Cut.Output("cut", display_name="cut")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, mark: torch.Tensor, around: float, megapixels: float, outline: bool = False) -> io.NodeOutput:
        height, width = picture.shape[1:3]
        said = mark.amax(0).float().cpu().numpy()
        area = places.of(said, width, height)
        if not area.any():
            raise ValueError("Nothing is marked, so nothing can change.")
        box, across, down = places.view(places.bounds(area), width, height, around, round(megapixels * 1024 * 1024))
        rows, columns = box.rows
        piece = sized(picture[:, rows, columns, :3], across, down)
        inside = torch.from_numpy(area[rows, columns].astype(np.float32))[None, ..., None]
        place = sized(inside, across, down)[..., 0]
        cut = CutOut(picture, area, places.kept(said, width, height), box, file_of(cls.hidden))
        if outline:
            cut = replace(cut, outlined=place[0].numpy() > 0.5)
            piece = _each(piece, lambda one: ring.drawn(one, cut.outlined))
        return io.NodeOutput(piece, place.to(piece.device), cut)


class Redraw(io.ComfyNode):
    """The denoise, and the two things the filling model needs with it.

    Below 1 it sees the old picture under the mark, the less closely the more may change. At 1 the place is hidden from
    it, all but a thin rim, so that what it draws ends inside the mark instead of being cut off by it. A wider rim
    brings the old colour back.
    """

    LOOK = ((0.65, 0.3), (0.8, 0.15))

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightRedraw",
            display_name="Redraw the place",
            category="Underlight",
            inputs=[
                io.Mask.Input("place"),
                io.Float.Input("denoise", default=1.0, min=0.3, max=1.0, step=0.05, tooltip="1 puts something new there. Less starts from the old picture and keeps its colours and shapes."),
            ],
            outputs=[
                io.Float.Output("strength", display_name="denoise"),
                io.Float.Output("look", display_name="how closely to look"),
                io.Mask.Output("hidden_place", display_name="what is hidden"),
            ],
        )

    @classmethod
    def execute(cls, place: torch.Tensor, denoise: float) -> io.NodeOutput:
        if denoise < 1:
            return io.NodeOutput(denoise, float(np.interp(denoise, *zip(*cls.LOOK))), torch.zeros_like(place))
        hidden = np.stack([places.soft(one > 0.5, _SEEN) >= 1 for one in place.cpu().numpy()]).astype(np.float32)
        return io.NodeOutput(1.0, 1.0, torch.from_numpy(hidden).to(place))


class PutBack(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightPutBack",
            display_name="Put it back",
            category="Underlight",
            inputs=[
                io.Image.Input("piece"),
                Cut.Input("cut"),
                io.Int.Input("edge", default=_EDGE, min=0, max=256, tooltip="How many pixels the change takes to fade in. The fade lies inside the mark."),
                io.Boolean.Input("same_colours", default=True, tooltip="Take out the slight colour shift a model leaves everywhere."),
            ],
            outputs=[io.Image.Output("picture", display_name="picture")],
        )

    @classmethod
    def execute(cls, piece: torch.Tensor, cut: CutOut, edge: int, same_colours: bool) -> io.NodeOutput:
        fading = places.soft(cut.area[cut.box.rows], edge)
        return io.NodeOutput(_together(piece, cut, lambda old, drawn: fading, same_colours))


class PutBackWhatChanged(io.ComfyNode):
    """For an edit model, which leaves alone what the words do not name. The way back for a sampler that fills a hole is `PutBack`."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightPutBackWhatChanged",
            display_name="Put back what changed",
            category="Underlight",
            description="The mark says what is meant, the change says where it ends: a jumper turns red to its last stitch although only the chest was marked.",
            inputs=[
                io.Image.Input("piece"),
                Cut.Input("cut"),
                io.Int.Input("edge", default=_EDGE, min=0, max=256, tooltip="How many pixels the change takes to fade out. The fade lies around what changed."),
            ],
            outputs=[io.Image.Output("picture", display_name="picture")],
        )

    @classmethod
    def execute(cls, piece: torch.Tensor, cut: CutOut, edge: int) -> io.NodeOutput:
        box, (height, width) = cut.box, cut.area.shape
        if cut.outlined is not None:
            before = sized(cut.picture[:1, box.rows[0], box.rows[1], :3], piece.shape[2], piece.shape[1])[0].float().cpu().numpy()
            piece = _each(piece[..., :3], lambda one: ring.gone(before, one, cut.outlined))
        goes_on = (box.left > 0, box.top > 0, box.right < width, box.bottom < height)
        reached = []

        def share(old: np.ndarray, drawn: np.ndarray) -> np.ndarray:
            reached.append(reach.found(old, drawn, cut.area[box.rows], cut.kept[box.rows], edge, goes_on))
            return reached[-1].share

        picture = _together(piece, cut, share, True)
        return io.NodeOutput(picture, ui={"underlight_facts": [{"reach": one.told()} for one in reached]})


def _together(piece: torch.Tensor, cut: CutOut, share_of: Callable[[np.ndarray, np.ndarray], np.ndarray], same_colours: bool) -> torch.Tensor:
    rows, columns = cut.box.rows
    result = cut.picture.repeat(len(piece) if len(cut.picture) == 1 else 1, 1, 1, 1)
    for index, drawn in enumerate(sized(piece[..., :3], cut.box.width, cut.box.height).to(cut.picture)):
        old = result[index, rows, columns, :3]
        before, after = old.float().cpu().numpy(), drawn.float().cpu().numpy()
        fading = share_of(before, after)
        if same_colours:
            drawn = drawn + torch.from_numpy(meeting.settled(before, after, fading)).to(drawn)
        share = torch.from_numpy(fading)[..., None].to(cut.picture)
        result[index, rows, columns, :3] = torch.where(share > 0, old + (drawn.clamp(0, 1) - old) * share, old)
    return result


class KeepTheRest(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeep",
            display_name="Save, the rest untouched",
            category="Underlight",
            description="Writes the change into the original file's own pixels. Everything else keeps its bytes, its 16 bits, its transparency and its colour profile.",
            inputs=[
                io.Image.Input("picture"),
                Cut.Input("cut"),
                io.String.Input("filename_prefix", default="underlight/sheet"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, cut: CutOut, filename_prefix: str) -> io.NodeOutput:
        before = cut.picture[0, ..., :3]
        lies = cut.old or places.Box(0, 0, before.shape[1], before.shape[0])
        original = pixels.read(cut.file) if cut.file else None
        if original is None or original.size != (lies.width, lies.height):
            original = pixels.Pixels(_bytes(before[lies.rows]))
        if cut.old:
            original = original.on_paper(lies.left, lies.top, before.shape[1], before.shape[0])
        original = replace(original, texts=texts_of(cls.hidden))
        saved = []
        for image in picture[..., :3]:
            changed = cut.area if cut.old else (image != before).any(-1).cpu().numpy()
            folder, name, count, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), image.shape[1], image.shape[0])
            file = f"{name}_{count:05}_.png"
            pixels.write(Path(folder) / file, original.with_change(changed, image.float().cpu().numpy()))
            saved.append(ui.SavedResult(file, subfolder, io.FolderType.output))
        return io.NodeOutput(ui=ui.SavedImages(saved))


def sized(image: torch.Tensor, width: int, height: int) -> torch.Tensor:
    if image.shape[1:3] == (height, width):
        return image
    turned = torch.nn.functional.interpolate(image.movedim(-1, 1).float(), size=(height, width), mode="bicubic", antialias=True)
    return turned.movedim(1, -1).clamp(0, 1).to(image)


def _each(pictures: torch.Tensor, change: Callable[[np.ndarray], np.ndarray]) -> torch.Tensor:
    return torch.stack([torch.from_numpy(change(one.float().cpu().numpy())) for one in pictures]).to(pictures)


def _bytes(colours: torch.Tensor) -> np.ndarray:
    return (colours.float().cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)
