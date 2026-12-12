# SPDX-License-Identifier: Apache-2.0
"""Find which custom-node pack provides a node type (ComfyUI-Manager's public node map)."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

MAP_URL = "https://raw.githubusercontent.com/Comfy-Org/ComfyUI-Manager/main/extension-node-map.json"
MAX_AGE = 7 * 24 * 3600


def cache_path() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return Path(base) / "comfykit" / "extension-node-map.json"


def load_map(refresh: bool = False, timeout: float = 60.0) -> dict:
    path = cache_path()
    fresh = path.is_file() and time.time() - path.stat().st_mtime < MAX_AGE
    if refresh or not fresh:
        with urllib.request.urlopen(MAP_URL, timeout=timeout) as resp:
            data = resp.read()
        json.loads(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return json.loads(path.read_text(encoding="utf-8"))


def lookup(node_types: list[str], node_map: dict) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {t: [] for t in node_types}
    for repo, entry in node_map.items():
        if not isinstance(entry, list) or not entry:
            continue
        names = entry[0] if isinstance(entry[0], list) else []
        meta = entry[1] if len(entry) > 1 and isinstance(entry[1], dict) else {}
        pattern = meta.get("nodename_pattern")
        for node_type in node_types:
            hit = node_type in names
            if not hit and pattern:
                try:
                    hit = re.search(pattern, node_type) is not None
                except re.error:
                    hit = False
            if hit:
                found[node_type].append({"repo": repo, "title": meta.get("title_aux") or repo.rsplit("/", 1)[-1]})
    return found
