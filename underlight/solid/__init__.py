from ..stage import solids
from . import desk, keeping
from .keeping import file_of, in_pose, kept, pose_of, size_of, skin_of, stands


def nodes() -> list:
    from .nodes import KeepSolid, LikePicture, OnTheWay, OpenSolid

    return [OnTheWay, LikePicture, KeepSolid, OpenSolid]


__all__ = ["desk", "file_of", "in_pose", "kept", "nodes", "pose_of", "size_of", "skin_of", "stands"]

solids.bring(keeping)
