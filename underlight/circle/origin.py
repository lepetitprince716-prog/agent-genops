"""For a node that keeps a picture in its own bits: the file the picture came from, and the graph that goes into the new one."""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import folder_paths

if TYPE_CHECKING:
    from comfy_api.latest import io

_LOADERS = ("LoadImage", "LoadImageOutput")


def file_of(hidden: io.HiddenHolder, port: str = "picture") -> Path | None:
    """The file behind an input, when it comes straight from a loader. It has bits and marks that ComfyUI's picture has not."""
    prompt = hidden.prompt or {}
    source = prompt.get(hidden.unique_id, {}).get("inputs", {}).get(port)
    node = prompt.get(source[0], {}) if isinstance(source, list) else {}
    name = node.get("inputs", {}).get("image")
    if node.get("class_type") not in _LOADERS or not isinstance(name, str):
        return None
    return Path(folder_paths.get_annotated_filepath(name, folder_paths.get_output_directory() if node["class_type"] == "LoadImageOutput" else None))


def texts_of(hidden: io.HiddenHolder) -> dict[str, str]:
    from comfy.cli_args import args

    if args.disable_metadata:
        return {}
    return {name: json.dumps(value) for name, value in {"prompt": hidden.prompt, **(hidden.extra_pnginfo or {})}.items() if value}
