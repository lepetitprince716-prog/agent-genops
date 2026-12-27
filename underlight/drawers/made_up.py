"""A made-up library for the tests: model files that have a true header and nothing behind it, and small pictures."""
from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

from PIL import Image, PngImagePlugin

from .families import families

Sizes = dict[str, tuple[int, ...]]


def weights(path: Path, sizes: Sizes, notes: dict[str, str] | None = None) -> Path:
    told: dict[str, Any] = {name: {"dtype": "F16", "shape": list(size), "data_offsets": [0, 0]} for name, size in sizes.items()}
    head = json.dumps({**told, **({"__metadata__": notes} if notes else {})}).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<Q", len(head)) + head)
    return path


def of_family(family: str) -> Sizes:
    """The painting blocks of a base model: every size it is known for, as deep as the family is told apart by."""
    known = families()[family]
    blocks: Sizes = {}
    for name, sizes in known.sizes.items():
        layered = name.startswith(("blocks_N", "layers_N", "double_blocks_N"))
        for number, size in enumerate(sorted(sizes)):
            for layer in range(known.layers or 2) if layered else [number]:
                blocks[name.replace("_N", f"_{layer}", 1).replace("_N", f"_{number}").replace("N", str(number))] = size
    return blocks


def base(path: Path, family: str, notes: dict[str, str] | None = None) -> Path:
    return weights(path, {f"model.diffusion_model.{name}.weight": size for name, size in of_family(family).items()}, notes)


def style(path: Path, family: str, notes: dict[str, str] | None = None, way: str = "lora") -> Path:
    sizes: Sizes = {}
    for name, (out, into) in of_family(family).items():
        block = f"diffusion_model.{name}"
        if way == "lora":
            sizes |= {f"{block}.lora_A.weight": (16, into), f"{block}.lora_B.weight": (out, 16)}
        elif way == "lokr":
            sizes |= {f"{block}.lokr_w1": (4, 4), f"{block}.lokr_w2_a": (out // 4, 8), f"{block}.lokr_w2_b": (8, into // 4)}
        else:
            sizes |= {f"{block}.hada_w1_a": (out, 8), f"{block}.hada_w1_b": (8, into), f"{block}.hada_w2_a": (out, 8), f"{block}.hada_w2_b": (8, into)}
    return weights(path, sizes, notes)


def picture(path: Path, texts: dict[str, str] | None = None, size: tuple[int, int] = (64, 48), color: tuple[int, ...] = (120, 160, 170)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    note = PngImagePlugin.PngInfo()
    for name, text in (texts or {}).items():
        note.add_text(name, text)
    Image.new("RGBA" if len(color) == 4 else "RGB", size, color).save(path, pnginfo=note)
    return path
