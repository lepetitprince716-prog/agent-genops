from __future__ import annotations

import numpy as np
import torch
from comfy_api.latest import io

from .. import finish, keep
from .asked import Mistake, by_itself


class SkinBack(io.ComfyNode):
    """A model that draws a face anew gives it a skin of its own, mostly a lighter one."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightSkinBack",
            display_name="Keep the colour of the skin",
            category="Underlight",
            description="Finds the faces and hands of the picture before, and gives their skin back its colour where a model shifted it. When the words name light, make-up, sunburn, a mask or somebody else, the new skin stays. A blush or mud on it stays too, and the skin beside it comes back.",
            is_input_list=True,
            inputs=[
                io.Image.Input("picture"),
                io.Image.Input("before"),
                io.String.Input("words", default="", tooltip="What was asked for."),
            ],
            outputs=[io.Image.Output("result", display_name="picture")],
        )

    @classmethod
    def execute(cls, picture: list[torch.Tensor], before: list[torch.Tensor], words: list[str]) -> io.NodeOutput:
        new, old = picture[0], before[0][0, ..., :3].float().cpu().numpy()
        mistake = by_itself("\n".join(words))
        if not mistake.most or new.shape[1:3] != old.shape[:2]:
            return io.NodeOutput(new)
        if keep.in_one_colour(old) and not keep.in_one_colour(new[0, ..., :3].float().cpu().numpy()):  # an old photo that got its colours: its grey or brown was no skin
            return io.NodeOutput(new)
        places = finish.people_in(old)
        if not places:
            return io.NodeOutput(new)
        done = [_back(old, one, places, mistake) for one in new]
        return io.NodeOutput(torch.stack(done))


def _back(old: np.ndarray, new: torch.Tensor, places: list[tuple[str, keep.Box]], mistake: Mistake) -> torch.Tensor:
    colours = new[..., :3].float().cpu().numpy()
    kept = keep.skin_back(old, colours, places, *mistake).picture
    result = new.clone()
    moved = torch.from_numpy((kept != colours).any(2)).to(new.device)
    result[..., :3][moved] = torch.from_numpy(kept).to(new)[moved]
    return result
