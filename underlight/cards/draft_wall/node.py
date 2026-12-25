from __future__ import annotations

from math import ceil
from typing import Any

import comfy.model_management
import comfy.sample
import comfy.samplers
import comfy.utils
import numpy as np
import torch
from comfy_api.latest import io, ui
from comfy_execution.utils import get_executing_context

from ...hub import jobs
from .lines import MOST, drafts


class Drafts(io.ComfyNode):
    """Many small pictures, one for each line of words. All words are read before the first picture is drawn, so that the two models change places once."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightDrafts",
            display_name="Many small drafts",
            category="Underlight",
            description="Draws many small pictures in one run, one for each line of words, and saves every one of them. All lines are read before the first picture is drawn, so the text encoder and the picture model change places only once.",
            inputs=[
                io.Model.Input("model"),
                io.Clip.Input("clip"),
                io.Vae.Input("vae"),
                io.Sampler.Input("sampler"),
                io.Sigmas.Input("sigmas", tooltip="The steps of each draft, from a scheduler node."),
                io.Latent.Input("paper", tooltip="The size of one draft."),
                io.String.Input("words", multiline=True, tooltip="One picture on each line."),
                io.Int.Input("count", default=MOST, min=1, max=MOST, tooltip="With fewer lines than this, they are drawn again with other seeds. More lines are left out."),
                io.Float.Input("cfg", default=1.0, min=1.0, max=30.0, step=0.1, tooltip="How closely the drafts keep to the words. Above 1 every step takes twice as long."),
                io.Int.Input("seed", default=0, min=0, max=2**53 - 1, control_after_generate=True, tooltip="Of the first draft. Each one after it has the next."),
                io.String.Input("begins", default="", multiline=True, tooltip="Pictures in the output folder that the drafts begin from, one on each line. Empty: from nothing."),
                io.Float.Input("denoise", default=0.8, min=0.05, max=1.0, step=0.05, tooltip="How far they go from those pictures."),
            ],
            outputs=[io.Image.Output("drafts", display_name="drafts", tooltip="All of them as one batch, in the order they were drawn.")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, model: Any, clip: Any, vae: Any, sampler: Any, sigmas: torch.Tensor, paper: dict[str, Any], words: str, count: int, cfg: float, seed: int, begins: str = "", denoise: float = 0.8) -> io.NodeOutput:
        empty = comfy.sample.fix_empty_latent_channels(model, paper["samples"][:1], paper.get("downscale_ratio_spacial"), paper.get("downscale_ratio_temporal"))
        files = [file.strip() for file in begins.splitlines() if file.strip()]
        wall = drafts(words, count, seed, len(files), denoise)
        read = {line: clip.encode_from_tokens_scheduled(clip.tokenize(line)) for line in dict.fromkeys([*(draft.words for draft in wall), *([""] if cfg > 1 else [])])}
        pictures = [_opened(vae, file, empty) for file in files]
        turns = [sigmas if draft.begins is None else _from(sigmas, draft.denoise) for draft in wall]
        bar, done, seen, saved = comfy.utils.ProgressBar(sum(len(turn) - 1 for turn in turns)), 0, [], []
        job = get_executing_context()
        name = jobs.file_name(job.prompt_id if job else "")
        for place, (draft, turn) in enumerate(zip(wall, turns)):
            comfy.model_management.throw_exception_if_processing_interrupted()
            guider = comfy.samplers.CFGGuider(model)
            guider.set_conds(read[draft.words], read[""] if cfg > 1 else _nothing(read[draft.words]))
            guider.set_cfg(cfg)
            start = empty if draft.begins is None else pictures[draft.begins]
            drawn = guider.sample(comfy.sample.prepare_noise(start, draft.seed), start, sampler, turn, callback=lambda step, *_: bar.update_absolute(done + step + 1), disable_pbar=True, seed=draft.seed)
            done += len(turn) - 1
            seen.append(_seen(vae, drawn).cpu())
            saved += ui.ImageSaveHelper.save_images(seen[-1], name, io.FolderType.output, cls)
            if job:
                jobs.arrived(job.prompt_id, place, _file(saved[-1]))
        return io.NodeOutput(torch.cat(seen), ui={"images": saved, "underlight_facts": [{"prompt": draft.words, "seed": draft.seed} for draft in wall]})


def _from(sigmas: torch.Tensor, denoise: float) -> torch.Tensor:
    """The end of the same way, begun where this much of it is left, with proportionally fewer steps."""
    steps = len(sigmas) - 1
    left = max(ceil(steps * denoise - 1e-6), 1)
    places = np.linspace(steps * (1 - denoise), steps, left + 1)
    return torch.from_numpy(np.interp(places, np.arange(steps + 1), sigmas.cpu().numpy())).to(sigmas)


def _nothing(said: list[Any]) -> list[Any]:
    """What `ConditioningZeroOut` makes. A model that draws at CFG 1 never reads it, but it has to be there."""
    return [[torch.zeros_like(read), {**more, **({"pooled_output": torch.zeros_like(more["pooled_output"])} if more.get("pooled_output") is not None else {})}] for read, more in said]


def _opened(vae: Any, file: str, empty: torch.Tensor) -> torch.Tensor:
    import folder_paths
    from PIL import Image

    with Image.open(folder_paths.get_annotated_filepath(file)) as opened:
        picture = torch.from_numpy(np.array(opened.convert("RGB"), dtype=np.float32) / 255)[None]
    fold = vae.spacial_compression_encode()
    sized = comfy.utils.common_upscale(picture.movedim(-1, 1), empty.shape[-1] * fold, empty.shape[-2] * fold, "lanczos", "center").movedim(1, -1)
    return vae.encode(sized)


def _seen(vae: Any, drawn: torch.Tensor) -> torch.Tensor:
    pictures = vae.decode(drawn)
    return pictures.reshape(-1, *pictures.shape[-3:])


def _file(saved: Any) -> str:
    return "/".join(filter(None, (saved.subfolder.replace("\\", "/"), saved.filename)))
