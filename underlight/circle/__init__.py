from . import bringing, desk


def nodes() -> list:
    from .cutting import CutOutPlace, KeepTheRest, PutBack, PutBackWhatChanged, Redraw

    return [CutOutPlace, Redraw, PutBack, PutBackWhatChanged, KeepTheRest]


__all__ = ["desk", "nodes"]
