from . import bringing, desk


def nodes() -> list:
    from .cutting import CutOutPlace, HowMuch, KeepTheRest, PutBack

    return [CutOutPlace, HowMuch, PutBack, KeepTheRest]


__all__ = ["desk", "nodes"]
