from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import comfy.sample
import comfy.samplers
import comfy.utils
import latent_preview
import numpy as np
import torch
from comfy_api.latest import io
from comfy_extras.nodes_model_patch import AnimaLLLiteApply
from PIL import Image

from ..circle import cutting
from ..circle.area import GRID, Box
from ..circle.origin import file_of
from . import grain, joining, rings

_MOST = 16384
_SHOWN = 768
_BLANK = (250, 249, 243)


class MorePaper(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightMorePaper",
            display_name="Lay it on larger paper",
            category="Underlight",
            description="The picture lies on a larger sheet. What is new is still empty: mirrored at the edge, so that whatever is drawn there begins with the right colours.",
            inputs=[
                io.Image.Input("picture"),
                *(io.Int.Input(side, default=0, min=0, max=_MOST, tooltip="Pixels of new paper on this side.") for side in ("left", "top", "right", "bottom")),
            ],
            outputs=[io.Image.Output("paper", display_name="paper"), cutting.Cut.Output("cut", display_name="cut")],
            hidden=[io.Hidden.prompt, io.Hidden.unique_id],
        )

    @classmethod
    def execute(cls, picture: torch.Tensor, left: int, top: int, right: int, bottom: int) -> io.NodeOutput:
        height, width = picture.shape[1:3]
        old = Box(left, top, left + width, top + height)
        whole = Box(0, 0, old.right + right, old.bottom + bottom)
        paper = torch.from_numpy(_mirrored(_colours(picture), old, whole))[None]
        area = np.ones(paper.shape[1:3], bool)
        area[old.rows] = False
        return io.NodeOutput(paper, cutting.CutOut(paper, area, np.zeros_like(area), whole, file_of(cls.hidden), old))


class RingByRing(io.ComfyNode):
    """No model draws much more than it sees. So the paper fills in rings, each going on from what is there by then."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightRingByRing",
            display_name="Draw ring after ring",
            category="Underlight",
            description="Fills the empty paper around a picture from the inside out. What a ring drew small is gone over once more in full size. The old picture is not touched.",
            inputs=[
                io.Image.Input("picture"),
                cutting.Cut.Input("cut"),
                io.Model.Input("model"),
                io.ModelPatch.Input("filler"),
                io.Vae.Input("vae"),
                io.Conditioning.Input("positive"),
                io.Conditioning.Input("negative"),
                io.Int.Input("seed", default=0, min=0, max=2**53 - 1),
                io.Int.Input("steps", default=8, min=1, max=60),
                io.Float.Input("cfg", default=1.0, min=1.0, max=20.0, step=0.1),
                io.Combo.Input("sampler_name", options=comfy.samplers.KSampler.SAMPLERS, default="euler"),
                io.Combo.Input("scheduler", options=comfy.samplers.KSampler.SCHEDULERS, default="simple"),
                io.Float.Input("ring", default=0.75, min=0.1, max=0.95, step=0.05, tooltip="How much of what the model sees may be new at once. More goes faster, and things begin to come twice."),
                io.Float.Input("megapixels", default=1.0, min=0.25, max=4.0, step=0.05, tooltip="The size this model draws best."),
                io.Float.Input("sharpen", default=0.4, min=0.0, max=1.0, step=0.05, tooltip="The denoise of the second pass, where a ring was drawn small. 0 leaves it soft."),
                io.Float.Input("look", default=0.5, min=0.0, max=1.0, step=0.05, tooltip="How closely the second pass keeps to the first."),
                io.Int.Input("edge", default=6, min=0, max=64, tooltip="Pixels over which the second pass meets what is finished. They lie in the new part."),
                io.Boolean.Input("same_grain", default=True, optional=True, tooltip="Film grain and rough paper go on into the new part."),
            ],
            outputs=[io.Image.Output("result", display_name="result")],
        )

    @classmethod
    def execute(cls, picture, cut, model, filler, vae, positive, negative, seed, steps, cfg, sampler_name, scheduler, ring, megapixels, sharpen, look, edge, same_grain=False) -> io.NodeOutput:
        whole, old = Box(0, 0, picture.shape[2], picture.shape[1]), cut.old
        plan = rings.plan(old, whole, ring, round(megapixels * 2**20))
        tiles = plan.tiles if sharpen else []
        paper = _colours(picture).copy()
        shown = _Shown(paper, cut.area, comfy.utils.ProgressBar((len(plan.rings) + len(tiles)) * steps))
        paint = _Painter(model, filler, vae, positive, negative, steps, cfg, sampler_name, scheduler, edge)

        for number, (before, view) in enumerate(plan.rings):
            seen = _shared(before, view.box)
            lies = _moved(seen, view.box)
            place = np.ones((view.box.height, view.box.width), bool)
            place[lies.rows] = False
            piece = _mirrored(paper[seen.rows], lies, _at_zero(view.box))
            drawn = paint(piece, place, view.across, view.down, seed + number, 1.0, 1.0, shown.over(view.box, place))
            _lay(paper, drawn, view.box)
            shown.finished(paper, view.box)
        rough = cut.area.copy()
        for number, box in enumerate(tiles):
            place = rough[box.rows]
            if not place.any():
                continue
            down, across = (max(1, round(side / GRID)) * GRID for side in place.shape)
            drawn = paint(paper[box.rows], place, across, down, seed + 1000 + number, sharpen, look, shown.over(box, place))
            _lay(paper, drawn, box)
            shown.finished(paper, box)
            rough[box.rows] = False
        if same_grain:
            paper = grain.carried_on(paper, cut.area)
        paper[old.rows] = _colours(picture)[old.rows]
        return io.NodeOutput(torch.from_numpy(paper)[None])


@dataclass(frozen=True)
class _Painter:
    model: object
    filler: object
    vae: object
    positive: object
    negative: object
    steps: int
    cfg: float
    sampler: str
    scheduler: str
    edge: int

    def __call__(self, piece: np.ndarray, place: np.ndarray, across: int, down: int, seed: int, denoise: float, look: float, show: Callable) -> np.ndarray:
        """The piece with its place drawn. What lies around it comes back as it was."""
        image = cutting.sized(torch.from_numpy(np.ascontiguousarray(piece))[None], across, down)
        mask = cutting.sized(torch.from_numpy(place.astype(np.float32))[None, ..., None], across, down)[..., 0]
        hidden = (mask > 0.5).float() if denoise == 1 else torch.zeros_like(mask)
        latent = comfy.sample.fix_empty_latent_channels(self.model, self.vae.encode(image))
        cells = torch.nn.functional.max_pool2d((mask > 0.01).float()[None], 8)
        cells = torch.nn.functional.max_pool2d(cells, 3, 1, 1)
        held = AnimaLLLiteApply().apply_patch(self.model, self.filler, image, look, 0.0, 1.0, hidden)[0]
        previewer = latent_preview.get_previewer(held.load_device, held.model.latent_format)

        def step(number: int, clean: torch.Tensor, _now: torch.Tensor, _all: int) -> None:
            show(previewer.decode_latent_to_preview_image("JPEG", clean)[1] if previewer else None)

        sampled = comfy.sample.sample(
            held, comfy.sample.prepare_noise(latent, seed), self.steps, self.cfg, self.sampler, self.scheduler, self.positive, self.negative, latent,
            denoise=denoise, noise_mask=cells[0][None], callback=step, disable_pbar=True, seed=seed)
        decoded = self.vae.decode(sampled)
        decoded = decoded.reshape(-1, *decoded.shape[-3:])[:1]
        known, fresh = _colours(image), _colours(decoded)
        if denoise == 1:
            fresh = fresh + joining.ring(known, fresh, _colours(hidden[..., None])[..., 0] > 0)
            return np.where(place[..., None], _sized(fresh, piece), piece)
        fresh = fresh + joining.tile(known, fresh)
        around = Box(0, 0, piece.shape[1], piece.shape[0])
        cut = cutting.CutOut(torch.from_numpy(np.ascontiguousarray(piece))[None], place, np.zeros_like(place), around, None)
        return cutting.PutBack.execute(torch.from_numpy(_sized(fresh, piece))[None], cut, self.edge, True).args[0][0].numpy()


class _Shown:
    """What one sees meanwhile: the whole paper, the old picture sharp on it, and the piece that is being drawn."""

    def __init__(self, paper: np.ndarray, empty: np.ndarray, bar: comfy.utils.ProgressBar):
        self.share = min(1.0, _SHOWN / max(paper.shape[:2]))
        self.size = tuple(max(1, round(side * self.share)) for side in paper.shape[1::-1])
        self.bar, self.done = bar, 0
        self.sheet = _picture(paper).resize(self.size, Image.Resampling.BOX)
        self.sheet.paste(_BLANK, mask=_mask(empty).resize(self.size, Image.Resampling.BOX))

    def over(self, box: Box, place: np.ndarray) -> Callable:
        where, mask = self._where(box), _mask(place)

        def show(piece: Image.Image | None) -> None:
            self.done += 1
            sheet = self.sheet
            if piece:
                sheet = sheet.copy()
                size = (where[2] - where[0], where[3] - where[1])
                sheet.paste(piece.convert("RGB").resize(size, Image.Resampling.BICUBIC), where, mask.resize(size))
            self.bar.update_absolute(self.done, preview=("JPEG", sheet, _SHOWN))

        return show

    def finished(self, paper: np.ndarray, box: Box) -> None:
        inside = _shared(box, Box(0, 0, paper.shape[1], paper.shape[0]))
        where = self._where(inside)
        self.sheet.paste(_picture(paper[inside.rows]).resize((where[2] - where[0], where[3] - where[1]), Image.Resampling.BOX), where)

    def _where(self, box: Box) -> tuple[int, int, int, int]:
        left, top = round(box.left * self.share), round(box.top * self.share)
        return left, top, max(left + 1, round(box.right * self.share)), max(top + 1, round(box.bottom * self.share))


def _colours(picture: torch.Tensor) -> np.ndarray:
    return picture[0, ..., :3].float().cpu().numpy()


def _sized(colours: np.ndarray, like: np.ndarray) -> np.ndarray:
    """In the size of another picture."""
    return cutting.sized(torch.from_numpy(colours).float()[None], like.shape[1], like.shape[0])[0].numpy()


def _picture(colours: np.ndarray) -> Image.Image:
    return Image.fromarray((colours * 255).round().clip(0, 255).astype(np.uint8))


def _mask(where: np.ndarray) -> Image.Image:
    return Image.fromarray(where.astype(np.uint8) * 255)


def _shared(one: Box, other: Box) -> Box:
    return Box(max(one.left, other.left), max(one.top, other.top), min(one.right, other.right), min(one.bottom, other.bottom))


def _moved(box: Box, to: Box) -> Box:
    return Box(box.left - to.left, box.top - to.top, box.right - to.left, box.bottom - to.top)


def _at_zero(box: Box) -> Box:
    return Box(0, 0, box.width, box.height)


def _mirrored(known: np.ndarray, old: Box, whole: Box) -> np.ndarray:
    return np.pad(known, ((old.top, whole.bottom - old.bottom), (old.left, whole.right - old.right), (0, 0)), mode="symmetric")


def _lay(paper: np.ndarray, piece: np.ndarray, box: Box) -> None:
    inside = _shared(box, Box(0, 0, paper.shape[1], paper.shape[0]))
    paper[inside.rows] = piece[_moved(inside, box).rows]
