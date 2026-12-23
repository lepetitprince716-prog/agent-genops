from . import desk
from .desk import named


def nodes() -> list:
    from .nodes import Example, LookAtExample, TakeOver

    return [Example, LookAtExample, TakeOver]


__all__ = ["desk", "named", "nodes"]
