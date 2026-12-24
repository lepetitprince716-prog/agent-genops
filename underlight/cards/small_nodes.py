from typing import Any

from comfy_api.latest import io

from ..hub import texts
from .foreign import REFUSED
from .sizes import SIZES


class Shape(io.ComfyNode):
    """One choice instead of two numbers, in sizes every model of the desk was trained for."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightShape",
            display_name="Shape of the picture",
            category="Underlight",
            description="Width and height in one choice: a wide, a square or a tall picture of about one megapixel.",
            inputs=[io.Combo.Input("shape", options=list(SIZES), default="wide", tooltip=", ".join(f"{shape}: {width} x {height}" for shape, (width, height) in SIZES.items()))],
            outputs=[io.Int.Output("width", display_name="width"), io.Int.Output("height", display_name="height")],
        )

    @classmethod
    def execute(cls, shape: str) -> io.NodeOutput:
        return io.NodeOutput(*SIZES[shape])


class Words(io.ComfyNode):
    """Words that come in by a wire only. A text box fed by a wire would leave an empty field on the card."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightWords",
            display_name="Words",
            category="Underlight",
            description="Hands on the words that come in by a wire, without the empty space around them. It has no field of its own, so a subgraph shows no empty one.",
            inputs=[io.String.Input("words", force_input=True)],
            outputs=[io.String.Output("text", display_name="words")],
        )

    @classmethod
    def validate_inputs(cls, words: str | None = None) -> bool | str:
        """A wire is None here. What it brings is only known in `execute`."""
        if words and words.startswith(REFUSED):
            return words.removeprefix(REFUSED)
        return words is None or bool(words.strip()) or _nothing_written()

    @classmethod
    def execute(cls, words: str) -> io.NodeOutput:
        if not words.strip():  # some models draw undressed people when nobody says anything
            raise ValueError(_nothing_written())
        return io.NodeOutput(words.strip())


class Variety(io.ComfyNode):
    """A turbo model lays every seed out alike. With other words in its first steps it does not."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightVariety",
            display_name="Variety",
            category="Underlight",
            description="Makes pictures of the same words differ more. The words are disturbed while the picture is laid out, and read as they are after that. Put it right before the sampler.",
            inputs=[
                io.Model.Input("model"),
                io.Conditioning.Input("words"),
                io.Float.Input("strength", default=0.5, min=0.0, max=10.0, step=0.01, tooltip="How far the picture may go from the usual one. 0 changes nothing."),
                io.Float.Input("until", default=0.25, min=0.0, max=1.0, step=0.01, tooltip="The part of the steps that is disturbed. 0.25 is the first quarter."),
                io.Int.Input("seed", default=0, min=0, max=2**53 - 1, control_after_generate=True, tooltip="Another number goes another way. The same one goes farther along the same way as the strength grows."),
            ],
            outputs=[io.Model.Output("changed", display_name="model"), io.Conditioning.Output("said", display_name="words")],
        )

    @classmethod
    def execute(cls, model: Any, words: list[Any], strength: float, until: float, seed: int) -> io.NodeOutput:
        import torch

        if not strength or not until:
            return io.NodeOutput(model, words)
        dice, first, rest = torch.Generator("cpu").manual_seed(seed), [], []
        for read, more in words:
            noise = torch.randn(read.shape, generator=dice, dtype=torch.float32).to(read.device)
            spread = read.float().std(dim=-1, keepdim=True)
            first.append([(read.float() + noise * spread * strength).to(read.dtype), {**more, "start_percent": 0.0, "end_percent": until}])
            rest.append([read, {**more, "start_percent": until, "end_percent": 1.0}])
        return io.NodeOutput(model, first + rest)


def _nothing_written() -> str:
    return texts.say(texts.nearest(texts.computers()), "cards.nothing_written")
