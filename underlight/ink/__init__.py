from . import weighing


def nodes() -> list:
    from .node import Hand, Ink

    return [Hand, Ink]


def line_drawing(picture, hand: str):
    """How much ink lies on every pixel of a line drawing a model made, 0 to 1, twice as large."""
    from .lines import line_drawing as drawn

    return drawn(picture, hand)


__all__ = ["line_drawing", "nodes", "weighing"]
