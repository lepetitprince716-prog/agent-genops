from __future__ import annotations

from typing import Any

from . import casting, desk


def nodes() -> list:
    from .nodes import KeepFigure, StillThem

    return [KeepFigure, StillThem]


def open_door(server: Any) -> None:
    from .door import open_door

    open_door(server)


__all__ = ["casting", "desk", "nodes", "open_door"]
