"""What must not leave this computer with a card: where things lie, who works here, keys, and what somebody wrote or drew before."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..hub import private
from .needs import plain

_FILE = re.compile(r"\.(safetensors|ckpt|pt|pth|bin|gguf|onnx|sft|png|jpe?g|webp|gif|mp4|webm|mov|mkv|wav|mp3|flac|ogg|glb|gltf|obj|ply|txt|json|yaml)$", re.I)
_SECRET_NAMES = re.compile(r"(api|access|auth|secret|private).{0,2}(key|token)|^(key|token|password|passwd|secret|cookie|credential)s?$|_(token|key|password|secret)$", re.I)


class Cleaner:
    """Goes over everything that leaves. `found` counts what was taken out, by kind, so that the person can be told."""

    def __init__(self, comfy: Path | None = None) -> None:
        self.found: Counter[str] = Counter()

    def value(self, value: Any, name: str = "") -> Any:
        if isinstance(value, dict):
            return {self.text(key): self.value(each, key) for key, each in value.items()}
        if isinstance(value, list):
            return [self.value(each, name) for each in value]
        if not isinstance(value, str) or not value:
            return value
        if _SECRET_NAMES.search(name):
            self.found["keys"] += 1
            return ""
        return self.file(value) if _FILE.search(value) and "\n" not in value else self.text(value)

    def file(self, value: str) -> str:
        """The plain name of a file. The folder it lay in says how somebody keeps their things."""
        name, _, where = value.partition(" [")
        if plain(name) != name:
            self.found["folders"] += 1
        return self.text(plain(name)) + (f" [{where}" if where else "")

    def text(self, value: str) -> str:
        def out(kind: str, found: str) -> str:
            self.found[kind] += 1
            return ""

        return private.cleaned(value, out)
