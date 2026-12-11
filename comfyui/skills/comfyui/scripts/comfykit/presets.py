# SPDX-License-Identifier: Apache-2.0
"""Tested starting settings per model family, read from data/presets.json."""

from __future__ import annotations

import json
import shlex
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "presets.json"
FLAG_FOR = {"steps": "--steps", "cfg": "--cfg", "sampler": "--sampler", "scheduler": "--scheduler",
            "size": "--size", "denoise": "--denoise"}


@lru_cache(maxsize=1)
def families() -> dict[str, dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))["families"]


def guess(name: str) -> list[str]:
    """Families whose match strings occur in a model file name, best (longest match) first."""
    low = name.lower()
    scored = []
    for fid, fam in families().items():
        best = max((len(m) for m in fam.get("match", []) if m.lower() in low), default=0)
        if best:
            scored.append((best, fid))
    return [fid for _, fid in sorted(scored, reverse=True)]


def run_flags(settings: dict) -> str:
    parts = []
    for key, flag in FLAG_FOR.items():
        if settings.get(key) is not None:
            parts.append(f"{flag} {shlex.quote(str(settings[key]))}")
    return " ".join(parts)
