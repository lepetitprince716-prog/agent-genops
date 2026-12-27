from . import desk


def nodes() -> list:
    from .nodes import GradeClip, GradeColours, KeepGrade

    return [GradeColours, KeepGrade, GradeClip]


__all__ = ["desk", "nodes"]
