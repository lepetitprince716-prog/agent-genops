from . import drawing


def nodes() -> list:
    from .shape import Shape

    return [Shape]


__all__ = ["drawing", "nodes"]
