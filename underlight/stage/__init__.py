from . import blending, desk
from .desk import put_down
from .scene import read as read_stage


def nodes() -> list:
    from .nodes import SetTheStage, TakePose

    return [SetTheStage, TakePose]


__all__ = ["blending", "desk", "nodes", "put_down", "read_stage"]
