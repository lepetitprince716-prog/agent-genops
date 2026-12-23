from . import desk


def nodes() -> list:
    from .nodes import SetTheStage

    return [SetTheStage]


__all__ = ["desk", "nodes"]
