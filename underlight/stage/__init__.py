from . import desk


def nodes() -> list:
    from .nodes import SetTheStage, TakePose

    return [SetTheStage, TakePose]


__all__ = ["desk", "nodes"]
