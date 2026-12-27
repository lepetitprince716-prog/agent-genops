from ..hub import Handed, jobs, operations, table
from . import batch, dials, draft_wall, drawing, first_part, foreign, giving, holding, knobs, lighter, on_the_canvas, selling, sets, shelf, takes, timing, trying, turning, wearing
from .dials import SIZE, Dial, whole
from .drawing import not_here
from .takes import Taken, kind, loadable, on_top

posters = Handed("poster")
operations.cards.bring(shelf)
table.selling.bring(selling)
jobs.less.bring(lighter)


def nodes() -> list:
    from .draft_wall.node import Drafts
    from .small_nodes import Shape, Variety, Words

    return [Shape, Words, Variety, Drafts]


def ready() -> None:
    """ComfyUI has loaded us and is about to answer."""
    from ..hub import Call, Comfy, places
    from . import from_editor

    start = places.last_start()
    from_editor.listen(Call("en", "page", start.places, Comfy(start.url)))


__all__ = [
    "SIZE", "Dial", "Taken", "batch", "dials", "draft_wall", "drawing", "first_part", "foreign", "giving", "holding", "kind", "knobs", "laying", "lighter", "loadable", "nodes", "not_here", "on_the_canvas", "on_top", "picking", "posters",
    "pretend", "ready", "selling", "sets", "shelf", "takes", "timing", "trying", "turning", "wearing", "whole",
]
