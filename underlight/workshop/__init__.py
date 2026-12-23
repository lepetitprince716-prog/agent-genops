from __future__ import annotations

from ..cards import giving as given_away, shelf
from ..hub import places, texts
from . import desk, files, own_card


def ready() -> None:
    """The cards of the person who runs this ComfyUI go on the shelf."""
    own_card.open_shelf(places.last_start().places)


shelf.bring(own_card.on_shelf)
texts.bring(own_card.said)
given_away.own.bring(desk)

__all__ = ["desk", "files", "own_card", "ready"]
