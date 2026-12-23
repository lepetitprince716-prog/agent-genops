from typing import Any

from . import desk


def nodes() -> list:
    from .nodes import FeelForms, KeepLight, PlaceLamps

    return [FeelForms, PlaceLamps, KeepLight]


def open_door(server: Any) -> None:
    from .door import open_door

    open_door(server)


__all__ = ["desk", "nodes", "open_door"]
