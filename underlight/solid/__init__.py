from . import desk
from .keeping import file_of, kept, size_of, skin_of


def nodes() -> list:
    from .nodes import KeepSolid, OnTheWay, OpenSolid

    return [OnTheWay, KeepSolid, OpenSolid]


__all__ = ["desk", "file_of", "kept", "nodes", "size_of", "skin_of"]
