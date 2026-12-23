from typing import Any

from . import desk
from .desk import before_lamps


def nodes() -> list:
    from .nodes import FeelForms, KeepLight, PlaceLamps

    return [FeelForms, PlaceLamps, KeepLight]


def open_door(server: Any) -> None:
    from .door import open_door

    open_door(server)


__all__ = ["before_lamps", "desk", "nodes", "open_door"]
