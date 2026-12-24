"""What the page needs to make lines thicker and thinner under the hand."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated
from urllib.parse import urlencode

from ..hub import Answer, Call, Trouble, operation, path_of

if TYPE_CHECKING:
    import numpy as np

STROKES = ".strokes.png"
SIDE = 1600
FINE, WIDE, ZERO = 8, 12, 128
"""How the three bytes of a pixel are written. `desk/page/strokes/weigh.js` reads them."""


@operation(doors=("page",))
def open_strokes(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """The lines of a drawing with the width of each, so that the page can draw them thicker or thinner at once."""
    from PIL import Image

    from ..drawings import files
    from ..trace import REACH, THINNEST

    path = path_of(call, sheet, version)
    if not files.clear_beside(path).is_file():
        raise Trouble("not_a_drawing")
    beside = path.with_name(path.stem + STROKES)
    if not beside.is_file():
        _keep(beside, files.own_cover(path))
    with Image.open(path) as opened:
        share = min(1.0, SIDE / max(opened.size))
    folder = path.parent.relative_to(call.places.output.resolve()).as_posix()
    return Answer({
        "strokes": f"/api/view?{urlencode({'filename': beside.name, 'subfolder': folder, 'type': 'output', 'at': beside.stat().st_mtime_ns})}",
        "reach": REACH, "thinnest": THINNEST * share,
    })


def _keep(path: Path, cover: np.ndarray) -> None:
    import numpy as np
    from PIL import Image

    from ..trace import strokes

    height, width = cover.shape
    if (share := SIDE / max(height, width)) < 1:
        cover = np.asarray(Image.fromarray(cover).resize((round(width * share), round(height * share)), Image.Resampling.BOX), np.float32)
    its = strokes(cover)
    # Further out than the first byte tells, 16 pixels, nothing is drawn, however heavy the nearest line is.
    bytes_ = np.stack([its.inside * FINE + ZERO, its.half * WIDE, its.dark * 255 * (its.inside * FINE > -ZERO)], 2)
    whole = path.with_name(path.name + ".part")
    Image.fromarray(np.rint(np.clip(bytes_, 0, 255)).astype(np.uint8)).save(whole, "png")
    whole.replace(path)
