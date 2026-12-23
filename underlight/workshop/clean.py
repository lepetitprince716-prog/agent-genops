"""What must not leave this computer with a card: where things lie, who works here, keys, and what somebody wrote or drew before."""
from __future__ import annotations

import getpass
import re
import socket
from collections import Counter
from pathlib import Path
from typing import Any

from .needs import plain

_FILE = re.compile(r"\.(safetensors|ckpt|pt|pth|bin|gguf|onnx|sft|png|jpe?g|webp|gif|mp4|webm|mov|mkv|wav|mp3|flac|ogg|glb|gltf|obj|ply|txt|json|yaml)$", re.I)
_SECRET_NAMES = re.compile(r"(api|access|auth|secret|private).{0,2}(key|token)|^(key|token|password|passwd|secret|cookie|credential)s?$|_(token|key|password|secret)$", re.I)
_SECRETS = re.compile(r"\b(?:sk|pk|hf|ghp|gho|ghs|glpat|xox[abp]|pst|AIza|r8|key)[-_]?[A-Za-z0-9_\-]{16,}\b|\bBearer\s+\S+|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*|\b[A-Fa-f0-9]{32,}\b|\b(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])[A-Za-z0-9+/]{40,}={0,2}")
_PATHS = re.compile(r"(?:\\\\[\w.$-]+\\|\b[A-Za-z]:[\\/])[^\s\"'<>|*?]*|(?<![\w:/.])/(?:home|Users|mnt|media|root|data|workspace|Volumes|opt|var|tmp|srv)/[^\s\"'<>|]*|(?<!\w)~/[^\s\"'<>|]*")
_ADDRESSES = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b|\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b|\bhttps?://(?:localhost|[\w-]+\.local|\d[\d.]*)(?::\d+)?\S*")


class Cleaner:
    """Goes over everything that leaves. `found` counts what was taken out, by kind, so that the person can be told."""

    def __init__(self, comfy: Path | None = None) -> None:
        self.found: Counter[str] = Counter()
        names = {getpass.getuser(), Path.home().name, socket.gethostname()}
        self._names = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", re.I) for name in names if len(name) > 2 and name.lower() not in ("user", "admin", "root", "home", "owner", "comfyui", "runner")]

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
        for kind, pattern in (("folders", _PATHS), ("keys", _SECRETS), ("addresses", _ADDRESSES), *(("names", name) for name in self._names)):
            value, count = pattern.subn("", value)
            self.found[kind] += count
        return value
