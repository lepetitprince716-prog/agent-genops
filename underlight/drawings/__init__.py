from . import desk


def nodes() -> list:
    from .flat_nodes import LayFlats, SaveFlats
    from .line_nodes import PictureToLines, SaveLines, TakeDrawing

    return [TakeDrawing, PictureToLines, SaveLines, LayFlats, SaveFlats]


__all__ = ["desk", "nodes"]
