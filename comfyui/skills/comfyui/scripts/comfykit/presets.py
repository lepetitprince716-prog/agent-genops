# SPDX-License-Identifier: Apache-2.0
"""Tested starting settings per model family, read from data/presets.json."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .models import MODEL_SUFFIXES
from .report import shell_quote

DATA = Path(__file__).resolve().parents[2] / "data" / "presets.json"
FLAG_FOR = {"steps": "--steps", "cfg": "--cfg", "sampler": "--sampler", "scheduler": "--scheduler",
            "size": "--size", "denoise": "--denoise"}


@lru_cache(maxsize=1)
def families() -> dict[str, dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))["families"]


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def guess(name: str) -> list[str]:
    """Families whose match strings occur in a model file name, best first.

    A family scores the total length of its distinct match strings found in the name, so a variant
    that matches both the family word and its own word (noobai + vpred) beats the plain family.

    A match string counts when it occurs as written, or, when it is 6 or more letters and digits
    long, with separators ignored on both sides (qwen-image finds qwen_image_fp8.safetensors)."""
    low, key = name.lower(), _key(name)
    scored = []
    for fid, fam in families().items():
        hits = {_key(m) for m in fam.get("match", []) if m.lower() in low or (len(_key(m)) >= 6 and _key(m) in key)}
        if hits:
            scored.append((sum(len(h) for h in hits), fid))
    return [fid for _, fid in sorted(scored, key=lambda item: (-item[0], item[1]))]



def guess_graph(graph: dict) -> list[str]:
    """Families of the base model files a workflow loads (LoRA files left out), best first."""
    found: list[str] = []
    for node in graph.values():
        if "lora" in node.get("class_type", "").lower():
            continue
        for value in node.get("inputs", {}).values():
            if isinstance(value, str) and value.lower().endswith(MODEL_SUFFIXES):
                found += [fid for fid in guess(value.replace("\\", "/").rsplit("/", 1)[-1]) if fid not in found]
    return found


def native_long_side(fid: str) -> int | None:
    """The long side of a family's tested default size, e.g. 1024 for 832x1216."""
    size = families().get(fid, {}).get("settings", {}).get("default", {}).get("size")
    try:
        return max(int(v) for v in str(size).lower().split("x"))
    except ValueError:
        return None


def run_flags(settings: dict) -> str:
    parts = []
    for key, flag in FLAG_FOR.items():
        if settings.get(key) is not None:
            parts.append(f"{flag} {shell_quote(str(settings[key]))}")
    return " ".join(parts)
