# SPDX-License-Identifier: Apache-2.0
"""What a server can load, and what a model file on disk really is."""

from __future__ import annotations

import difflib
import json
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MODEL_SUFFIXES = (".safetensors", ".sft", ".ckpt", ".pt", ".pth", ".bin", ".gguf")
# Where ComfyUI looks for each kind of file (newer folder first, older alias second).
FOLDERS = {
    "checkpoint": ("checkpoints",),
    "diffusion_model": ("diffusion_models", "unet"),
    "vae": ("vae",),
    "text_encoder": ("text_encoders", "clip"),
    "lora": ("loras",),
    "controlnet": ("controlnet",),
    "upscale_model": ("upscale_models",),
    "clip_vision": ("clip_vision",),
}
LOADER_HINT = {
    "checkpoint": "Load Checkpoint (CheckpointLoaderSimple)",
    "diffusion_model": "Load Diffusion Model (UNETLoader)",
    "vae": "Load VAE (VAELoader)",
    "text_encoder": "Load CLIP (CLIPLoader / DualCLIPLoader)",
    "lora": "LoraLoader or LoraLoaderModelOnly",
    "controlnet": "Load ControlNet Model",
    "upscale_model": "Load Upscale Model",
    "clip_vision": "Load CLIP Vision",
}
MAX_HEADER = 100 * 1024 * 1024
# Below this similarity two file names are treated as different models (v6 vs juggernautXL_v9 scores 0.12,
# anima-aesthetic vs anima-base 0.62, NoobAI eps vs v-pred 0.53; dreamshaper8 vs dreamshaper_8 scores 1.0).
SAME_FILE = 0.75
KNOWN_FILES = Path(__file__).resolve().parents[2] / "data" / "files.json"


@dataclass
class FileInfo:
    path: str
    size_gb: float
    kind: str  # one of FOLDERS keys, "gguf", "pickle", "lfs-pointer", "broken", "unknown"
    base: str | None = None
    notes: list[str] = field(default_factory=list)


def read_safetensors_header(path: Path) -> tuple[dict, dict, int]:
    """Return (tensor entries, metadata, byte offset where tensor data starts)."""
    with path.open("rb") as fh:
        head = fh.read(8)
        if len(head) < 8:
            raise ValueError("file is shorter than a safetensors header")
        (length,) = struct.unpack("<Q", head)
        if length <= 0 or length > MAX_HEADER:
            raise ValueError("header length is impossible: the file is incomplete or not safetensors")
        header = json.loads(fh.read(length))
    meta = header.pop("__metadata__", None) or {}
    return header, meta, 8 + length


def _has(keys: list[str], *needles: str) -> bool:
    return any(any(n in k for n in needles) for k in keys)


def classify_keys(keys: list[str]) -> str:
    if _has(keys, "lora_up", "lora_down", "lora_A", "lora_B", "lora_unet_", "lora_te", ".hada_", ".lokr_", "lora.down", "lora.up"):
        return "lora"
    if _has(keys, "control_model.", "input_hint_block", "controlnet_"):
        return "controlnet"
    diffusion = _has(keys, "model.diffusion_model.", "double_blocks.", "single_blocks.", "joint_blocks.",
                     "input_blocks.", "transformer_blocks.", "single_transformer_blocks.",
                     "double_stream_blocks.", "single_stream_blocks.", "x_embedder.", "t_embedder.",
                     "noise_refiner.", "context_refiner.")
    vae = _has(keys, "first_stage_model.", "decoder.up", "decoder.conv_in", "encoder.down", "decoder.up_blocks")
    if _has(keys, "model.diffusion_model.") and _has(keys, "first_stage_model.", "conditioner.", "cond_stage_model."):
        return "checkpoint"
    if diffusion:
        return "diffusion_model"
    if _has(keys, "vision_model.encoder"):
        return "clip_vision"
    if _has(keys, "text_model.encoder.", "encoder.block.", "shared.weight", "embed_tokens", "model.layers."):
        return "text_encoder"
    if vae:
        return "vae"
    if _has(keys, "conv_first", "body.0.", "model.0.weight", "upconv1"):
        return "upscale_model"
    return "unknown"


def lora_base(keys: list[str], meta: dict) -> str | None:
    for key in ("modelspec.architecture", "ss_base_model_version", "ss_sd_model_name", "base_model"):
        value = meta.get(key)
        if value:
            return str(value)
    if _has(keys, "double_blocks", "single_blocks", "single_transformer_blocks"):
        return "flux-like (double/single blocks)"
    if _has(keys, "joint_blocks"):
        return "sd3-like (joint blocks)"
    if _has(keys, "lora_te2_", "te2_"):
        return "sdxl-like (two text encoders)"
    return None


def sniff(path: Path) -> FileInfo:
    size = path.stat().st_size
    info = FileInfo(str(path), round(size / 1e9, 3), "unknown")
    with path.open("rb") as fh:
        start = fh.read(64)
    if start.startswith(b"version https://git-lfs"):
        info.kind = "lfs-pointer"
        info.notes.append("this is a Git LFS pointer, not the model: download the real file")
        return info
    if start.startswith(b"GGUF"):
        info.kind = "gguf"
        info.notes.append("GGUF file: needs the ComfyUI-GGUF custom node and its Unet/CLIP loader nodes")
        return info
    suffix = path.suffix.lower()
    if suffix in (".ckpt", ".pt", ".pth", ".bin"):
        info.kind = "pickle"
        info.notes.append("pickle format can run code when loaded: prefer a .safetensors download")
        return info
    try:
        header, meta, data_start = read_safetensors_header(path)
    except (ValueError, OSError) as exc:
        info.kind = "broken"
        info.notes.append(f"cannot read the safetensors header: {exc}")
        return info
    keys = list(header)
    info.kind = classify_keys(keys)
    if info.kind == "lora":
        info.base = lora_base(keys, meta)
    elif meta.get("modelspec.architecture"):
        info.base = str(meta["modelspec.architecture"])
    last_end = max((v.get("data_offsets", [0, 0])[1] for v in header.values() if isinstance(v, dict)), default=0)
    if last_end and size < data_start + last_end:
        info.notes.append("file is smaller than its header says: the download is incomplete")
        info.kind = "broken"
    return info


def misplacement(info: FileInfo, folder: str) -> str | None:
    wanted = FOLDERS.get(info.kind)
    if not wanted or folder in wanted:
        return None
    return (
        f"{Path(info.path).name} is a {info.kind.replace('_', ' ')} but sits in models/{folder}/; "
        f"move it to models/{wanted[0]}/ and load it with {LOADER_HINT[info.kind]}"
    )


def scan_models_dir(models_dir: Path, limit: int = 400) -> list[tuple[str, FileInfo]]:
    found: list[tuple[str, FileInfo]] = []
    if not models_dir.is_dir():
        return found
    for path in sorted(models_dir.rglob("*")):
        if len(found) >= limit:
            break
        if path.is_file() and path.suffix.lower() in MODEL_SUFFIXES:
            folder = path.relative_to(models_dir).parts[0]
            found.append((folder, sniff(path)))
    return found


def _name_key(name: str) -> str:
    base = str(name).replace("\\", "/").rsplit("/", 1)[-1].lower()
    for suffix in MODEL_SUFFIXES:
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return re.sub(r"[^a-z0-9]", "", base)


def closest(options: list[str], value: str, n: int = 3) -> list[str]:
    """Options that are probably the model file `value` meant; empty for values that are not file names."""
    if not str(value).lower().endswith(MODEL_SUFFIXES):
        return []
    want = _name_key(value)
    scored = []
    for option in options:
        key = _name_key(option)
        if not key or not want:
            continue
        if key == want:
            score = 1.0
        elif min(len(key), len(want)) >= 8 and (key.startswith(want) or want.startswith(key)):
            score = 0.8
        else:
            score = difflib.SequenceMatcher(None, want, key).ratio()
        if score >= SAME_FILE:
            scored.append((score, option))
    scored.sort(key=lambda item: -item[0])
    return [option for _, option in scored[:n]]


def known_downloads(name: str) -> list[dict]:
    base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    rows = json.loads(KNOWN_FILES.read_text(encoding="utf-8"))["files"]
    return [row for row in rows if row["file"].lower() == base]


def loader_options(object_info: dict) -> dict[str, list[str]]:
    """Map an input name such as ckpt_name or lora_name to the model files the server offers.

    Only lists that hold at least one model file count, so sampler names or a detector's class
    names never show up as models."""
    out: dict[str, set[str]] = {}
    for spec in object_info.values():
        required = ((spec or {}).get("input") or {}).get("required") or {}
        optional = ((spec or {}).get("input") or {}).get("optional") or {}
        for name, config in {**required, **optional}.items():
            if not name.endswith("_name") and not name.startswith("clip_name"):
                continue
            options = combo_options(config)
            if options and any(o.lower().endswith(MODEL_SUFFIXES) for o in options):
                out.setdefault(name, set()).update(options)
    return {k: sorted(v) for k, v in sorted(out.items())}


def combo_options(config: Any) -> list[str] | None:
    if not isinstance(config, list) or not config:
        return None
    head = config[0]
    if isinstance(head, list):
        return [str(x) for x in head]
    if head == "COMBO" and len(config) > 1 and isinstance(config[1], dict):
        options = config[1].get("options")
        if isinstance(options, list):
            return [str(x) for x in options]
    return None


def check_graph(graph: dict, object_info: dict) -> tuple[list[str], list[dict]]:
    """Node types the server lacks, and literal inputs whose value is not among its options."""
    missing = sorted({n["class_type"] for n in graph.values() if n["class_type"] not in object_info})
    bad: list[dict] = []
    for node_id, node in graph.items():
        spec = object_info.get(node["class_type"])
        if not spec:
            continue
        inputs_spec = {**((spec.get("input") or {}).get("required") or {}),
                       **((spec.get("input") or {}).get("optional") or {})}
        for name, value in node["inputs"].items():
            if not isinstance(value, str) or name not in inputs_spec:
                continue
            options = combo_options(inputs_spec[name])
            if options is not None and value not in options:
                bad.append({"node": node_id, "class_type": node["class_type"], "input": name,
                            "value": value, "options": options})
    return missing, bad
