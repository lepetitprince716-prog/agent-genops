"""A made-up ComfyUI for tests: it knows every node our cards use, as a running one described them."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest import mock

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))


def comfy(graphics_card: str = "a card nobody measured") -> mock.Mock:
    def get(path: str) -> dict[str, Any]:
        kind = path.removeprefix("/object_info/")
        return {kind: NODES[kind]} if kind in NODES else {"devices": [{"name": graphics_card}]}

    running = mock.Mock()
    running.get.side_effect = get
    running.post.return_value = {"prompt_id": "p"}
    return running
