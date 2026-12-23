from typing import Any

from ..cards import wearing
from ..hub import jobs
from . import acting, drawer, finding, for_anyone, picture_file
from .away import put_aside
from .memory import block
from .worn import Wardrobe

__all__ = ["acting", "drawer", "finding", "for_anyone", "nodes", "open_door", "picture_file", "put_aside"]

wearing.bring(Wardrobe())
jobs.signs("underlight", block)


def open_door(server: Any) -> None:
    from .door import open_door

    open_door(server)


def nodes() -> list:
    from .three_nodes import ChooseBase, ChoosePicture, ChooseStyle

    return [ChooseBase, ChooseStyle, ChoosePicture]
