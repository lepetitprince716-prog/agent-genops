from . import desk


def nodes() -> list:
    from .painting import MorePaper, RingByRing

    return [MorePaper, RingByRing]


__all__ = ["desk", "nodes"]
