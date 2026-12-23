from . import desk


def nodes() -> list:
    from .nodes import TakeOver

    return [TakeOver]


__all__ = ["desk", "nodes"]
