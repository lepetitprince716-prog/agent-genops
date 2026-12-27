"""A made-up ComfyUI for tests: it knows every node our cards use, as a running one described them."""
from __future__ import annotations

import json
import unittest
from collections.abc import Callable
from dataclasses import replace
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


def moss_with_dials() -> shelf.Card:
    """New picture with MOSS-Image Base as it was while its CFG and steps could be turned, for tests of dials with wide ends."""
    card = shelf.ours()["text_to_picture"]
    dials = (*(dial for dial in card.choice("moss").dials), shelf.Dial("cfg", 1.5, 6, 0.1), shelf.Dial("steps", 10, 30, 1))
    turned = replace(card.choice("moss"), graph="../../captured/moss_with_dials.json", dials=dials, seconds={"RTX 5080": 5.5}, without=("moss-base-guide",))
    return replace(card, choices=tuple(turned if choice.id == "moss" else choice for choice in card.choices))


def with_cards(*ids: str) -> Callable[[Any], Any]:
    """For a test that also draws with cards of another part, which a piece of the pack may not have."""
    gone = [id for id in ids if not shelf.there(id)]
    return unittest.skipIf(gone, f"not in this piece: {', '.join(gone)}")
