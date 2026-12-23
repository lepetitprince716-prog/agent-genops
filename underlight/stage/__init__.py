from . import blending, desk, letters
from .desk import opened
from .scene import read as read_stage


def nodes() -> list:
    from .nodes import SetTheStage, TakePose

    return [SetTheStage, TakePose]


__all__ = ["blending", "desk", "letters", "nodes", "opened", "read_stage"]
