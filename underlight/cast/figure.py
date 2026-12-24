"""Somebody as a small cut-out, so that one sees who is meant. On an even ground the outline is reckoned. Elsewhere they are a small print until the model that finds outlines has looked, if it lies here."""
from __future__ import annotations

import hashlib
import secrets
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

LONGEST = 640
_RULE = 2
_MOST = 200
_ROOM = 0.02


def key_of(file: Path) -> str:
    stat = file.stat()
    return hashlib.sha256(f"{file}|{stat.st_mtime_ns}|{stat.st_size}|{_RULE}".encode()).hexdigest()[:24]


def path_of(data: Path, key: str) -> Path:
    return data / "figures" / f"{key}.webp"


def standing(data: Path, file: Path) -> tuple[str, bool]:
    """Its key at `/underlight/figure/`, and whether it was cut out."""
    from PIL import Image

    key = key_of(file)
    path = path_of(data, key)
    if path.is_file():
        with Image.open(path) as kept:
            return key, kept.has_transparency_data
    figure, cut = _cut(_whole(file))
    _keep(path, figure)
    return key, cut


def keep_cut(data: Path, key: str, picture: np.ndarray, cover: np.ndarray) -> None:
    """The model's outline takes the place of the print. Where it saw nobody, the print stays."""
    from PIL import Image

    if not key.isalnum():
        raise ValueError("a figure is kept under a plain key")
    if (cover > 0.5).any():
        _keep(path_of(data, key), _along(Image.fromarray((picture * 255).round().astype("uint8")), cover))


def _keep(path: Path, figure: Image.Image) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(f".{secrets.token_hex(4)}.new")
    figure.save(draft, "WEBP", quality=88)
    draft.replace(path)
    for old in sorted(path.parent.glob("*.webp"), key=lambda one: one.stat().st_mtime, reverse=True)[_MOST:]:
        old.unlink(missing_ok=True)


def _whole(file: Path) -> Image.Image:
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(file) as opened:
        whole = ImageOps.exif_transpose(opened)
        if whole.mode.startswith("I"):  # 16 bits of grey: Pillow makes white of everything above 255
            whole = Image.fromarray(np.clip(np.rint(np.asarray(whole) / 257), 0, 255).astype(np.uint8))
        whole = whole.convert("RGBA" if whole.has_transparency_data else "RGB")
    whole.thumbnail((LONGEST * 2, LONGEST * 2), Image.Resampling.LANCZOS)
    return whole


def _cut(whole: Image.Image) -> tuple[Image.Image, bool]:
    import numpy as np
    from PIL import Image

    from ..poster import flat_figure

    if whole.mode == "RGBA" and np.asarray(whole)[..., 3].min() < 250:
        cover = np.asarray(whole)[..., 3].astype(np.float32) / 255
    else:
        cover = flat_figure(np.asarray(whole.convert("RGB"), np.float32) / 255)
    if cover is None or not (cover > 0.5).any():
        print_ = whole.convert("RGB")
        print_.thumbnail((LONGEST, LONGEST), Image.Resampling.LANCZOS)
        return print_, False
    return _along(whole, cover), True


def _along(whole: Image.Image, cover: np.ndarray) -> Image.Image:
    import numpy as np
    from PIL import Image

    rows, columns = np.nonzero(cover > 0.5)
    height, width = cover.shape
    room = round(_ROOM * max(height, width))
    box = (max(columns.min() - room, 0), max(rows.min() - room, 0), min(columns.max() + 1 + room, width), min(rows.max() + 1 + room, height))
    figure = whole.convert("RGB")
    figure.putalpha(Image.fromarray((cover * 255).round().astype(np.uint8)))
    figure = figure.crop(box)
    figure.thumbnail((LONGEST, LONGEST), Image.Resampling.LANCZOS)
    return figure
