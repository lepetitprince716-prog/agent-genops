# SPDX-License-Identifier: Apache-2.0
"""Tested starting settings per model family, read from data/presets.json."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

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
    """Families whose match strings occur in a model file name, best (longest match) first.

    A match string counts when it occurs as written, or, when it is 6 or more letters and digits
    long, with separators ignored on both sides (qwen-image finds qwen_image_fp8.safetensors)."""
    low, key = name.lower(), _key(name)
    scored = []
    for fid, fam in families().items():
        best = 0
        for m in fam.get("match", []):
            mk = _key(m)
            if m.lower() in low or (len(mk) >= 6 and mk in key):
                best = max(best, len(mk))
        if best:
            scored.append((best, fid))
    return [fid for _, fid in sorted(scored, key=lambda item: (-item[0], item[1]))]


def run_flags(settings: dict) -> str:
    parts = []
    for key, flag in FLAG_FOR.items():
        if settings.get(key) is not None:
            parts.append(f"{flag} {shell_quote(str(settings[key]))}")
    return " ".join(parts)
