from __future__ import annotations

import re
from functools import lru_cache

Size = tuple[int, int]
Blocks = dict[str, Size]

_OUTER = re.compile(r"^(?:(?:model|diffusion_model|transformer|unet|net|base_model|lora_unet|lycoris|lora_transformer)[._])+")
_NOT_THE_PAINTER = ("first_stage_model", "conditioner", "cond_stage_model", "vae.", "text_encoders", "text_encoder")
_READER = re.compile(r"^(?:lora_te|text_encoder|te\d?[._]|conditioner|cond_stage|lora_prior_te|clip_[lg][._])")
_WAYS = (
    ("pair", ".lora_down.weight", ".lora_up.weight"), ("pair", ".lora_A.weight", ".lora_B.weight"),
    ("pair", ".lora_A.default.weight", ".lora_B.default.weight"), ("pair", ".lora.down.weight", ".lora.up.weight"), ("pair", "_lora.down.weight", "_lora.up.weight"),
    ("kron", ".lokr_w1", ""), ("kron", ".lokr_w1_a", ""), ("hadamard", ".hada_w1_a", ""), ("whole", ".diff", ""), ("whole", ".set_weight", ""),
)
# Some files keep these weights in one piece. ComfyUI lets a style reach each part on its own.
_JOINED = {"_proj_qkv": ("_proj_q", "_proj_k", "_proj_v"), "_attn_qkv": ("_attn_q_proj", "_attn_k_proj", "_attn_v_proj"), "_gate_up": ("_gate_layer", "_proj")}


def of_base(sizes: dict[str, tuple[int, ...]]) -> Blocks:
    """The weights of the part that paints, by plain name. Text reader and developer inside the same file are left out."""
    blocks = {
        _plain(name[:-7]): (size[0], size[1] * (2 if _packed(size, sizes.get(name + "_scale", ())) else 1))
        for name, size in sizes.items() if name.endswith(".weight") and len(size) >= 2 and not name.startswith(_NOT_THE_PAINTER)
    }
    for name, (out, into) in list(blocks.items()):
        for joined, parts in _JOINED.items():
            if name.endswith(joined):
                blocks.update({name.removesuffix(joined) + part: (out // len(parts), into) for part in parts})
    return blocks


def _packed(size: tuple[int, ...], scale: tuple[int, ...]) -> bool:
    """Weights of four bits lie two in a byte, with one scale for every sixteen."""
    return len(scale) == 2 and scale[1] * 16 == size[1] * 2


def of_style(sizes: dict[str, tuple[int, ...]]) -> tuple[Blocks, bool]:
    """What a style changes: for each block the output and input size it expects. Also whether it changes the text reader."""
    blocks: Blocks = {}
    reader = False
    for name, size in sizes.items():
        role = _role(name)
        if role is None:
            continue
        way, block, plain, other = role
        if way == "pair":
            found = (other[0], size[1]) if len(size) >= 2 and (other := sizes.get(other)) else None
        elif way == "kron":
            first, second = _product(block, "lokr_w1", sizes), _product(block, "lokr_w2", sizes)
            found = (first[0] * second[0], first[1] * second[1]) if first and second else None
        elif way == "hadamard":
            found = _product(block, "hada_w1", sizes)
        else:
            found = (size[0], size[1]) if len(size) >= 2 else None
        if found and plain:
            blocks[plain] = found
        elif found:
            reader = True
    return blocks, reader


@lru_cache(maxsize=200_000)
def _role(name: str) -> tuple[str, str, str, str] | None:
    """What a tensor of a style is for: the way it changes a block, the block, its plain name (empty for the text reader), and the tensor beside it.

    A thousand styles share a few thousand names, so each is worked out once."""
    for way, ending, other in _WAYS:
        if name.endswith(ending):
            block = name[: -len(ending)]
            return way, block, "" if _READER.match(block) else _diffusers_to_first_names(_plain(block)), block + other
    return None


def _product(block: str, part: str, sizes: dict[str, tuple[int, ...]]) -> Size | None:
    if (whole := sizes.get(f"{block}.{part}")) and len(whole) >= 2:
        return whole[0], whole[1]
    left, right = sizes.get(f"{block}.{part}_a"), sizes.get(f"{block}.{part}_b")
    if not left or not right or len(left) < 2 or len(right) < 2:
        return None
    # With a core tensor beside them, both halves are stored lying down.
    return (left[1] if f"{block}.{part.replace('w', 't')}" in sizes else left[0]), right[1]


def _plain(name: str) -> str:
    return _OUTER.sub("", name).replace(".", "_")


_STAGE = re.compile(r"^(down|up)_blocks_(\d)_(attentions|resnets|downsamplers|upsamplers)_(\d+)_?(.*)$")
_MIDDLE = re.compile(r"^mid_block_(attentions|resnets)_(\d+)_(.*)$")
_INSIDE = {"norm1": "in_layers_0", "conv1": "in_layers_2", "time_emb_proj": "emb_layers_1", "norm2": "out_layers_0", "conv2": "out_layers_3", "conv_shortcut": "skip_connection"}


def _diffusers_to_first_names(name: str) -> str:
    """Stable Diffusion's blocks go by two naming schemes. The files ComfyUI loads use the older one."""
    if middle := _MIDDLE.match(name):
        kind, number, rest = middle.groups()
        return f"middle_block_1_{rest}" if kind == "attentions" else f"middle_block_{2 * int(number)}_{_INSIDE.get(rest, rest)}"
    if not (stage := _STAGE.match(name)):
        return name
    way, block, kind, number, rest = stage[1], int(stage[2]), stage[3], int(stage[4]), stage[5]
    if way == "down":
        return f"input_blocks_{3 * block + 3}_0_op" if kind == "downsamplers" else f"input_blocks_{3 * block + number + 1}_{'1_' + rest if kind == 'attentions' else '0_' + _INSIDE.get(rest, rest)}"
    if kind == "upsamplers":
        return f"output_blocks_{3 * block + 2}_2_conv"
    return f"output_blocks_{3 * block + number}_{'1_' + rest if kind == 'attentions' else '0_' + _INSIDE.get(rest, rest)}"
