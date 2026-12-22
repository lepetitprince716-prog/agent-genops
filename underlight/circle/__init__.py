from . import desk


def nodes() -> list:
    from .cutting import CutOutPlace, KeepTheRest, PutBack

    return [CutOutPlace, PutBack, KeepTheRest]


__all__ = ["desk", "nodes"]
