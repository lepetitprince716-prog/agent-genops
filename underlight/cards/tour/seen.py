"""What can be said about a result without looking at it: that it is empty, one colour, or the picture it was made from."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from ...hub import pictures

if TYPE_CHECKING:
    from PIL import Image

_PLAIN = 1.5
"""Spread of the brightness, of 255, below which nothing is on a picture."""
_SAME = 0.4
"""Mean difference to the input, of 255, below which nobody sees one."""
_CLIPS = {".mp4", ".webm", ".mkv"}
_PICTURES = {".png", ".webp", ".jpg", ".jpeg", ".gif"}


def facts(result: Path, given: Path | None) -> dict[str, Any]:
    """`size`, `empty` and `same_as_input`, as far as this kind of file has them."""
    if result.suffix in _CLIPS:
        first, last, count = _ends(result)
        return {"size": list(first.size), "frames": count, "empty": is_plain(first) and is_plain(last), "stands_still": differs(first, last) < _SAME, "same_as_input": False}
    if result.suffix not in _PICTURES:
        return {"bytes": result.stat().st_size, "empty": result.stat().st_size == 0}
    from PIL import Image

    with Image.open(result) as opened:
        picture = _on_grey(opened)
    if given is None or given.suffix not in _PICTURES:
        return {"size": list(picture.size), "empty": is_plain(picture)}
    with Image.open(given) as opened:
        before = _on_grey(opened)
    return {"size": list(picture.size), "empty": is_plain(picture), "same_as_input": differs(before, picture) < _SAME}


def is_plain(picture: Image.Image) -> bool:
    from PIL import ImageStat

    return max(ImageStat.Stat(picture).stddev) < _PLAIN


def differs(one: Image.Image, other: Image.Image) -> float:
    """Mean difference of 255. Another shape is another picture."""
    from PIL import ImageChops, ImageStat

    if abs(one.width / one.height - other.width / other.height) > 0.02:
        return 255.0
    size = min(one.size, other.size)
    return sum(ImageStat.Stat(ImageChops.difference(one.resize(size), other.resize(size))).mean) / 3


def _on_grey(picture: Image.Image) -> Image.Image:
    """Lines on nothing are there only once something lies behind them."""
    from PIL import Image

    solid = picture.convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", solid.size, (128, 128, 128, 255)), solid).convert("RGB")


def _ends(clip: Path) -> tuple[Image.Image, Image.Image, int]:
    with pictures.opened_media(clip) as film:
        first, last, count = None, None, 0
        for frame in film.decode(video=0):
            first, last, count = first or frame, frame, count + 1
        return first.to_image(), last.to_image(), count
