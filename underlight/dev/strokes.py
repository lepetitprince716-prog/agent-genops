from __future__ import annotations

import math
import random

import numpy as np
import torch
from comfy_api.latest import io
from PIL import Image, ImageDraw

HATCHING = ("lines", "crossed", "waves", "rings", "rays", "dots")
_PAPER = 244


def drawn(words: str, width: int, height: int, strokes: int, contrast: float, hatching: str, seed: int) -> Image.Image:
    """Hatched strokes: every number is seen at once. The words and the seed decide where they lie."""
    chance = random.Random(f"{seed} {words}")
    image = Image.new("L", (width, height), _PAPER)
    pen = ImageDraw.Draw(image)
    ink = round(_PAPER * (1 - min(contrast / 8, 1)))
    wide = max(2, min(width, height) // 160)
    turn = chance.uniform(0.3, 1.2)
    middle = (width * chance.uniform(0.3, 0.7), height * chance.uniform(0.3, 0.7))
    far = math.hypot(width, height)
    for number in range(strokes):
        at = (number + chance.uniform(0.2, 0.8)) / strokes
        if hatching == "rings":
            reach = at * far / 2
            pen.ellipse([middle[0] - reach, middle[1] - reach, middle[0] + reach, middle[1] + reach], outline=ink, width=wide)
        elif hatching == "rays":
            angle = 2 * math.pi * at
            pen.line([*middle, middle[0] + far * math.cos(angle), middle[1] + far * math.sin(angle)], fill=ink, width=wide)
        elif hatching == "dots":
            for across in range(strokes):
                x, y, big = width * (across + chance.random()) / strokes, height * at, wide * chance.uniform(1, 4)
                pen.ellipse([x - big, y - big, x + big, y + big], fill=ink)
        elif hatching == "waves":
            pen.line([(x, height * at + math.sin(x / width * 9 + turn * 5) * height / 14) for x in range(0, width + 8, 8)], fill=ink, width=wide)
        else:
            for angle in (turn, -turn) if hatching == "crossed" else (turn,):
                along, off = (math.cos(angle), math.sin(angle)), (at - 0.5) * far
                x, y = width / 2 - off * along[1], height / 2 + off * along[0]
                pen.line([x - far * along[0], y - far * along[1], x + far * along[0], y + far * along[1]], fill=ink, width=wide)
    return image.convert("RGB")


class Strokes(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightStrokes",
            display_name="Strokes instead of a model",
            category="Underlight",
            inputs=[
                io.String.Input("words", multiline=True, default=""),
                io.Int.Input("width", default=1216, min=64, max=4096, step=16),
                io.Int.Input("height", default=832, min=64, max=4096, step=16),
                io.Int.Input("steps", default=24, min=1, max=200),
                io.Float.Input("cfg", default=5.0, min=0.0, max=20.0, step=0.1),
                io.Combo.Input("sampler_name", options=list(HATCHING), default="lines"),
                io.Int.Input("seed", default=0, min=0, max=2**64 - 1, control_after_generate=True),
            ],
            outputs=[io.Image.Output()],
        )

    @classmethod
    def execute(cls, words: str, width: int, height: int, steps: int, cfg: float, sampler_name: str, seed: int) -> io.NodeOutput:
        image = drawn(words, width, height, steps, cfg, sampler_name, seed)
        return io.NodeOutput(torch.from_numpy(np.asarray(image, np.float32) / 255)[None])
