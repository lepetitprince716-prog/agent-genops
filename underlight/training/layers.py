"""What a finished file is, told from the names and sizes of its layers alone. Nothing in it is opened that could run."""
from __future__ import annotations

import json
import re
import struct
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

LONGEST_HEADER = 100_000_000
_PART = re.compile(r"\.(lora_(?:down|up|A|B)(?:\.default)?\.weight|lora(?:_linear_layer)?\.(?:down|up)\.weight|alpha|dora_scale|(?:hada|lokr|oft|boft|glora)_[\w.]+|diff|diff_b)$")
_KINDS = (("lora_", "lora"), ("lora.", "lora"), ("hada_", "loha"), ("lokr_", "lokr"), ("oft_", "oft"))
_INWARDS = re.compile(r"^(lora_down|lora_A|lora\.down|hada_w1_b)")
_ROOTS = re.compile(r"^(lora_unet_|lora_transformer_|lycoris_|base_model\.model\.|model\.diffusion_model\.|diffusion_model\.|pipe\.(?:dit|unet)\.|transformer\.(?!blocks_)|unet\.|net\.)")
_LOADS = ("lora_", "lycoris_", "diffusion_model.")
_READER = re.compile(r"^(lora_te|text_encoder|te\d?[._]|lora_prior_te|conditioner\.)")
_STEP_FOLDER = re.compile(r"^(?:(?:global_)?step_?|checkpoint-)(\d+)$", re.I)
_STEP = re.compile(r"(?:step|_s|_u)[-_]?(\d+)|[-_](\d{7,})$|-save-(\d+)-\d+-\d+$", re.I)
# Many trainers write looks at all pictures with six digits, and steps with eight or nine.
_EPOCH = re.compile(r"epoch[-_]?(\d+)$|[-_](\d{6})$", re.I)


class Unfit(ValueError):
    """Why a file is no style we can take: a text `training.back.<why>`."""


@dataclass(frozen=True)
class Layers:
    """`base` is empty when no base we know of has such layers. `reader`: it changes the part that reads the words, too. `step` and `epoch`, a look at all pictures: 0 when nothing tells. `trainer`: only when the file says so. `names`: what a layer is called in the file, and as ComfyUI finds it. `alphas`: how strongly a layer acts, under the name ComfyUI looks for, where only the notes of the file tell it."""

    base: str
    base_name: str
    network: str
    rank: int
    count: int
    reader: bool
    step: int
    epoch: int
    trainer: str
    names: dict[str, str]
    alphas: dict[str, float]


@lru_cache(maxsize=None)
def _bases() -> list[dict[str, Any]]:
    return json.loads(Path(__file__).with_name("layers.json").read_text(encoding="utf-8"))["bases"]


def name_of(base: str) -> str:
    return next((one["is"] for one in _bases() if one["base"] == base), base)


def header(path: Path) -> tuple[dict[str, Any], dict[str, str]]:
    """The layers and the notes of a file that is whole."""
    if path.suffix.lower() != ".safetensors":
        raise Unfit("could_run" if path.suffix.lower() in (".ckpt", ".pt", ".pth", ".bin", ".pkl") else "other_kind")
    size = path.stat().st_size
    try:
        with open(path, "rb") as file:
            length, = struct.unpack("<Q", file.read(8))
            if not 2 <= length <= min(LONGEST_HEADER, size - 8):
                raise ValueError
            told = json.loads(file.read(length))
        notes = told.pop("__metadata__", None) or {}
        whole = 8 + length + max((layer["data_offsets"][1] for layer in told.values()), default=0)
    except (struct.error, ValueError, KeyError, TypeError, AttributeError) as error:
        raise Unfit("damaged") from error
    if whole != size:
        raise Unfit("damaged")
    return told, notes


def read(path: Path) -> Layers:
    told, notes = header(path)
    split = {name: (name[:part.start()], part[1]) for name in told if (part := _PART.search(name))}
    kinds = Counter(kind for _, part in split.values() for start, kind in _KINDS if part.startswith(start))
    if not kinds or len(split) < len(told) / 2:
        raise Unfit("no_style")
    drawing = {name: layer for name, (layer, _) in split.items() if not _READER.match(layer)}
    plain = {layer: _ROOTS.sub("", layer).replace(".", "_") for layer in set(drawing.values())}
    inwards = {plain[layer]: told[name]["shape"] for name, layer in drawing.items() if _INWARDS.match(split[name][1])}
    base = _base(set(plain.values()), inwards)
    ranks = Counter(shape[0] for shape in inwards.values() if shape)
    names = {name: _loaded(name, base["as"]) if name in drawing else name for name in told} if base else {}
    return Layers(base["base"] if base else "", base["is"] if base else "", kinds.most_common(1)[0][0], ranks.most_common(1)[0][0] if ranks else 0, len(plain), len(drawing) < len(split), *_when(path, notes), _trainer(notes), names, _alphas(told, notes, split, names))


def pairs(path: Path) -> tuple[int, int]:
    """How many layers were trained, and in how many of them a part is still nothing but zeros: those learnt nothing."""
    told, _ = header(path)
    found: dict[str, bool] = {}
    with open(path, "rb") as file:
        begins = 8 + struct.unpack("<Q", file.read(8))[0]
        for name, one in told.items():
            if part := _PART.search(name):
                start, end = one["data_offsets"]
                file.seek(begins + start)
                numbers = file.read(end - start)
                layer = name[:part.start()]
                found[layer] = found.get(layer, False) or part[1] != "alpha" and numbers.count(0) == len(numbers)
    return len(found), sum(found.values())


def _base(layers: set[str], inwards: dict[str, list[int]]) -> dict[str, Any] | None:
    found = []
    for base in _bases():
        hits = sum(bool(re.search(base["marks"], layer)) for layer in layers)
        where, width = base.get("width", ("$^", 0))
        if hits * 4 >= len(layers) and hits and all(shape[1] == width for layer, shape in inwards.items() if re.search(where, layer)):
            found.append((hits, base))
    return max(found, key=lambda one: one[0])[1] if found else None


def _loaded(name: str, root: str) -> str:
    """Some trainers write names that ComfyUI passes over without a word."""
    if name.startswith(_LOADS):
        return name
    layer, part = name[:_PART.search(name).start()], _PART.search(name)[0]
    layer = _ROOTS.sub("", layer)
    return f"{root}{layer.replace('.', '_') if root.endswith('_') else layer}{part}"


def _alphas(told: dict[str, Any], notes: dict[str, str], split: dict[str, tuple[str, str]], names: dict[str, str]) -> dict[str, float]:
    """diffusers writes it into the notes alone, where ComfyUI does not look."""
    said, found = _told(notes.get("lora_adapter_metadata")), {}
    for name, (layer, part) in split.items():
        of = layer.partition(".")[0]
        alpha = said.get(f"{of}.lora_alpha")
        plain = type(alpha) in (int, float) and 0 < alpha < 1 << 20 and not said.get(f"{of}.use_rslora") and not said.get(f"{of}.alpha_pattern")
        if plain and _INWARDS.match(part) and told[name]["shape"][:1] != [alpha] and f"{layer}.alpha" not in told:
            found[names.get(name, name).removesuffix(part) + "alpha"] = alpha
    return found


def _when(path: Path, notes: dict[str, str]) -> tuple[int, int]:
    """The step and the look at all pictures it was kept after. A note that is called step says it best: a name may hold a number of its own. Then the names, then the other notes."""
    folder, info = path.parent.name, _told(notes.get("training_info"))
    step = _noted(notes, ".step") or _first(_STEP_FOLDER.match(folder), _STEP.search(path.stem)) or _whole(notes.get("ss_steps")) or _noted(notes, "_step") or _whole(info.get("step"))
    return step, _first(_EPOCH.fullmatch(folder), _EPOCH.search(path.stem)) or _whole(notes.get("ss_epoch"))


def _first(*found: re.Match[str] | None) -> int:
    return next((int(number) for one in found if one for number in one.groups() if number), 0)


def _noted(notes: dict[str, str], end: str) -> int:
    return _whole(next((value for name, value in notes.items() if name.endswith(end)), ""))


def _whole(told: Any) -> int:
    return int(told) if str(told).isdigit() else 0


def _told(text: Any) -> dict[str, Any]:
    try:
        told = json.loads(text)
    except (TypeError, ValueError):
        return {}
    return told if isinstance(told, dict) else {}


def _trainer(notes: dict[str, str]) -> str:
    """The names of the layers do not tell: several trainers write the same ones."""
    return str(_told(notes.get("software")).get("name") or notes.get("modelspec.implementation_version", "").partition("/")[0])[:40]
