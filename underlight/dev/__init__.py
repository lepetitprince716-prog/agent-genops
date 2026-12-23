"""What helps to try the desk without a model. ComfyUI shows it only when it was started with UNDERLIGHT_DEV=1."""


def nodes() -> list:
    from .strokes import Strokes

    return [Strokes]
