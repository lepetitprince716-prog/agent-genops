from typing import Any

from ..cards import wearing
from ..hub import jobs, turned
from ..models import kept
from . import acting, away, drawer, finding, for_anyone, library, own, picture_file
from .away import put_aside
from .memory import block
from .worn import Wardrobe

__all__ = ["acting", "drawer", "finding", "for_anyone", "nodes", "open_door", "own", "picture_file", "put_aside"]

wearing.bring(Wardrobe())
turned.drawers.bring(library)
kept.drawers.bring(away)
jobs.signs("underlight", block)


def open_door(server: Any) -> None:
    from .door import open_door

    open_door(server)


def nodes() -> list:
    from .three_nodes import ChooseBase, ChoosePicture, ChooseStyle

    return [ChooseBase, ChooseStyle, ChoosePicture]
