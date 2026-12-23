from . import desk


def nodes() -> list:
    from .flat_nodes import LayFlats, SaveFlats
    from .line_nodes import ForLines, LinesOver, PictureToLines, SaveLines, TakeDrawing

    return [TakeDrawing, PictureToLines, ForLines, LinesOver, SaveLines, LayFlats, SaveFlats]


__all__ = ["desk", "nodes"]
