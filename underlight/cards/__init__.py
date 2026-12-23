from . import draft_wall, drawing, holding, knobs, on_the_canvas, trying, turning
from .drawing import not_here
from .takes import Taken, kind, loadable, on_top


def nodes() -> list:
    from .draft_wall.node import Drafts
    from .small_nodes import Shape, Words

    return [Shape, Words, Drafts]


def ready() -> None:
    """ComfyUI has loaded us and is about to answer."""
    from ..hub import places
    from ..hub.call import Call
    from ..hub.comfy import Comfy
    from . import from_editor

    start = places.last_start()
    from_editor.listen(Call("en", "page", start.places, Comfy(start.url)))


__all__ = ["Taken", "draft_wall", "drawing", "kind", "knobs", "loadable", "nodes", "not_here", "on_the_canvas", "on_top", "ready", "trying", "turning"]
