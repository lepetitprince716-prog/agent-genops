"""A made-up ComfyUI for tests: it knows every node our cards use, as a running one described them."""
from __future__ import annotations

import json
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from ..hub import Call, settings
from . import shelf

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))


def comfy(graphics_card: str = "a card nobody measured") -> mock.Mock:
    def get(path: str) -> dict[str, Any]:
        kind = path.removeprefix("/object_info/")
        return {kind: NODES[kind]} if kind in NODES else {"devices": [{"name": graphics_card}]}

    running = mock.Mock()
    running.get.side_effect = get
    running.post.return_value = {"prompt_id": "p"}
    return running


def one_at_a_time(call: Call) -> None:
    """For tests of what one press does whatever it makes: the person chose one picture last."""
    settings.change(call, "batch", count=1)


def with_cards(*ids: str) -> Callable[[Any], Any]:
    """For a test that also draws with cards of another part, which a piece of the pack may not have."""
    gone = [id for id in ids if not shelf.there(id)]
    return unittest.skipIf(gone, f"not in this piece: {', '.join(gone)}")
