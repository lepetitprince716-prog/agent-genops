from . import desk


def nodes() -> list:
    from .nodes import Example, LookAtExample, TakeOver

    return [Example, LookAtExample, TakeOver]


__all__ = ["desk", "nodes"]
