from __future__ import annotations

import os
import re
import time
from pathlib import Path

from .model import ModelTotals
from .paths import allowed, entries, is_dir, key, read_text, within

_EXTENSIONS = (".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".onnx", ".sft", ".pt2")
_NOT_MODELS = {"base_path", "is_default", "custom_nodes", "download_model_base"}


def extra_model_paths(yaml_file: Path) -> list[Path]:
    """Folders named by an extra_model_paths.yaml: sections of `key: value` or `key: |` blocks."""
    text = read_text(yaml_file)
    if text is None:
        return []
    sections: list[dict[str, list[str]]] = []
    entry_indent, block = 0, None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if block is not None and indent > entry_indent:
            sections[-1][block].append(stripped.strip("\"'"))
            continue
        block = None
        match = re.match(r"([^:]+):(?:\s+(.*))?$", stripped)
        if not match:
            continue
        name, value = match[1].strip(), re.sub(r"\s+#.*$", "", match[2] or "").strip()
        if indent == 0:
            sections.append({})
        elif sections:
            entry_indent = indent
            if value.startswith(("|", ">")):
                sections[-1][name] = []
                block = name
            else:
                sections[-1][name] = [value.strip("\"'")] if value else []
    folders = []
    for section in sections:
        base_text = (section.get("base_path") or [""])[0]
        base = yaml_file.parent / os.path.expanduser(base_text) if base_text else yaml_file.parent
        for name, lines in section.items():
            if name not in _NOT_MODELS:
                folders += [Path(os.path.normpath(base / line)) for line in lines if line]
    return folders


def distinct(folders: list[Path]) -> list[Path]:
    """Existing folders, without repeats and without ones inside another."""
    kept: list[Path] = []
    for folder in sorted((f for f in folders if is_dir(f)), key=lambda f: len(key(f))):
        if not any(within(folder, other) for other in kept):
            kept.append(folder)
    return kept


def summarised(folders: list[Path]) -> list[Path]:
    """Three or more category folders side by side are shown as their parent."""
    parents: dict[str, int] = {}
    for folder in folders:
        parents[key(folder.parent)] = parents.get(key(folder.parent), 0) + 1
    shown: dict[str, Path] = {}
    for folder in folders:
        pick = folder.parent if parents[key(folder.parent)] >= 3 and folder.parent != folder.parent.parent else folder
        shown.setdefault(key(pick), pick)
    return distinct(list(shown.values()))


class Counter:
    def __init__(self, deadline: float) -> None:
        self.deadline = deadline
        self._seen: dict[str, tuple[dict[str, int], bool]] = {}

    def files(self, folder: Path) -> tuple[dict[str, int], bool]:
        """Model files below a folder as {identity: size}, and whether the walk finished."""
        start = os.path.realpath(folder)
        if key(start) in self._seen:
            return self._seen[key(start)]
        found: dict[str, int] = {}
        visited: set[str] = set()
        queue, complete = [start], True
        while queue:
            if time.monotonic() > self.deadline:
                complete = False
                break
            current = queue.pop()
            if key(current) in visited or not allowed(current):
                continue
            visited.add(key(current))
            for entry in entries(Path(current)):
                try:
                    if entry.is_dir():
                        linked = entry.is_symlink() or _is_junction(entry)
                        queue.append(os.path.realpath(entry.path) if linked else entry.path)
                    elif entry.name.lower().endswith(_EXTENSIONS):
                        linked = entry.is_symlink()
                        real = os.path.realpath(entry.path) if linked else entry.path
                        if allowed(real):
                            found[key(real)] = os.stat(real).st_size if linked else entry.stat().st_size
                except OSError:
                    complete = False
        self._seen[key(start)] = found, complete
        return found, complete

    def totals(self, folders: list[Path]) -> tuple[ModelTotals, dict[str, int]]:
        merged: dict[str, int] = {}
        complete = True
        for folder in folders:
            found, whole = self.files(folder)
            merged.update(found)
            complete = complete and whole
        return ModelTotals(len(merged), sum(merged.values()), complete), merged


def _is_junction(entry: os.DirEntry) -> bool:
    try:
        return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)
    except OSError:
        return False
