from . import desk


def nodes() -> list:
    from .nodes import Detail, FindParts, KeepLarger, PutAllBack, ToSize

    return [Detail, FindParts, KeepLarger, PutAllBack, ToSize]


__all__ = ["desk", "nodes"]
