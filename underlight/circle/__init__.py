from . import bringing, desk


def nodes() -> list:
    from .cutting import CutOutPlace, Redraw, KeepTheRest, PutBack

    return [CutOutPlace, Redraw, PutBack, KeepTheRest]


__all__ = ["desk", "nodes"]
