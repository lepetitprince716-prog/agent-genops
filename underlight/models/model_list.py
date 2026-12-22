from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ..hub import Trouble, near

LIST = Path(__file__).with_name("models.json")


@lru_cache(maxsize=None)
def catalogue() -> dict[str, dict[str, Any]]:
    data = json.loads(LIST.read_text(encoding="utf-8"))
    return {part: {entry["id"]: entry for entry in data[part]} for part in ("files", "bundles", "styles", "terms")}


def bundle(wanted: str) -> dict[str, Any]:
    """A model or a style by its id."""
    known = {**catalogue()["bundles"], **catalogue()["styles"]}
    if wanted not in known:
        raise Trouble("unknown_bundle", given=wanted, nearest=", ".join(near(wanted, known)))
    return known[wanted]


def files(wanted: str) -> list[dict[str, Any]]:
    """The model files that belong together under this id."""
    return [catalogue()["files"][file] for file in bundle(wanted)["files"]]


def styles(base: str) -> list[dict[str, Any]]:
    """The styles that work on this model."""
    family = bundle(base).get("family")
    return [style for style in catalogue()["styles"].values() if style["base"] == family]


def link(source: dict[str, Any]) -> str:
    host = source["host"]
    if host == "huggingface":
        return f"https://huggingface.co/{source['repo']}/resolve/{source['revision']}/{quote(source['path'])}"
    if host == "modelscope":
        return f"https://modelscope.cn/models/{source['repo']}/resolve/{source['revision']}/{quote(source['path'])}"
    if host == "civitai":
        return f"https://civitai.com/api/download/models/{source['version']}"
    return source["url"]
