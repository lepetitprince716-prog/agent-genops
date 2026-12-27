"""A drawing as a file: read with all its bits, and kept twice, on white paper and with nothing behind the marks."""
from __future__ import annotations

import io
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

from ..circle import pixels
from ..hub import unseen
from ..trace import from_paper, ink, trace, weigh

CLEAR, OWN = ".clear.png", ".own.png"


@dataclass(frozen=True)
class Drawing:
    """`marks` is straight-alpha RGBA from 0 to 1. `deep` says that the file had 16 bits per colour. `profile` is empty for sRGB.
    `own` is how much ink lay where before the lines were made thicker or thinner."""

    marks: np.ndarray
    deep: bool = False
    dots: tuple[float, float] | None = None
    profile: bytes = b""
    own: np.ndarray | None = None

    @property
    def on_white(self) -> np.ndarray:
        cover = self.marks[..., 3:]
        return self.marks[..., :3] * cover + 1 - cover

    @property
    def size(self) -> tuple[int, int]:
        return self.marks.shape[1], self.marks.shape[0]


def clear_beside(path: Path) -> Path:
    return path.with_name(path.stem + CLEAR)


def picture(path: Path) -> Drawing:
    """Any picture file, in sRGB when it has 8 bits. One with 16 keeps its own profile."""
    if path.suffix.lower() == ".psd":
        from ..layers import flatten, read_psd

        document = read_psd(path)
        return Drawing(flatten(document), dots=_dots((document.dpi, document.dpi)))
    found = pixels.read(path)
    colours, profile = _in_srgb(found)
    clear = found.values.shape[2] in (2, 4)
    alpha = found.values[..., -1:].astype(np.float32) / found.most if clear else np.ones(colours.shape[:2] + (1,), np.float32)
    return Drawing(np.concatenate([colours, alpha], 2), found.most > 255, _dots(found.dots), profile)


def drawing(path: Path) -> Drawing | None:
    """The person's own marks as they are, or None when the file is no drawing on paper. What was taken off its paper before is not taken off again."""
    if (beside := clear_beside(path)).is_file():
        return picture(beside)
    found = picture(path)
    if (found.marks[..., 3] < 0.02).mean() > 0.1:
        return found
    rgb = found.on_white
    if (rgb.min(2) > 0.999).mean() > 0.3:
        return replace(found, marks=_off_white(rgb))
    taken = from_paper(rgb) if min(rgb.shape[:2]) >= 16 else None
    return replace(found, marks=taken.marks) if taken else None


def inked(path: Path, kind: str, detail: float, weight: float) -> Drawing:
    """Clean ink drawn after the picture."""
    found = picture(path)
    return in_ink(trace(found.on_white, kind, detail), weight, found)


def in_ink(cover: np.ndarray, weight: float, like: Drawing | None = None) -> Drawing:
    """Black lines with nothing behind them, thicker or thinner than they were drawn."""
    marks = ink(weigh(cover, weight))
    own = None if weight == 0.5 else cover
    return replace(like, marks=marks, profile=b"", own=own) if like else Drawing(marks, own=own)


def own_cover(path: Path) -> np.ndarray:
    """The lines of this file as wide as they were drawn first."""
    found = path.with_name(path.stem + OWN)
    return pixels.read(found).shares()[..., 0] if found.is_file() else picture(clear_beside(path)).marks[..., 3]


def keep(path: Path, drawn: Drawing, texts: dict[str, str] | None = None) -> None:
    """On white paper at `path`, and see-through beside it."""
    write(path, drawn.on_white, drawn, texts)
    write(clear_beside(path), drawn.marks, drawn)  # "Only the lines" hands this one out.
    if drawn.own is not None:
        write(path.with_name(path.stem + OWN), np.repeat(drawn.own[..., None], 3, 2), drawn)


def write(path: Path, colours: np.ndarray, like: Drawing, texts: dict[str, str] | None = None) -> None:
    kind = np.uint16 if like.deep else np.uint8
    values = np.rint(np.clip(colours, 0, 1).astype(np.float64) * np.iinfo(kind).max).astype(kind)
    pixels.write(path, pixels.Pixels(unseen.without_hidden(values) if values.shape[2] == 4 else values, profile=like.profile, dots=like.dots, texts=texts or {}))


def _off_white(rgb: np.ndarray) -> np.ndarray:
    """Marks that give exactly these colours again when they are laid on white."""
    cover = 1 - rgb.min(2, keepdims=True)
    colour = np.where(cover > 0, (rgb - 1 + cover) / np.maximum(cover, 1e-6), 0)
    return np.concatenate([colour.clip(0, 1), cover], 2).astype(np.float32)


def _dots(said: tuple[float, float] | None) -> tuple[float, float] | None:
    """Dots per inch where the file knows them. A TIFF that does not is read as 1, and a PSD takes nothing below that."""
    return said if said and all(1 < dots <= 30000 for dots in said) else None


def _in_srgb(found: pixels.Pixels) -> tuple[np.ndarray, bytes]:
    if not found.profile or found.values.shape[2] < 3:
        return found.shares(), b""
    if found.most > 255:
        return found.shares(), found.profile
    try:
        own = ImageCms.ImageCmsProfile(io.BytesIO(found.profile))
        if "sRGB" in ImageCms.getProfileDescription(own):
            return found.shares(), b""
        image = ImageCms.profileToProfile(Image.fromarray(found.values[..., :3]), own, ImageCms.createProfile("sRGB"), outputMode="RGB")
    except (ImageCms.PyCMSError, OSError):
        return found.shares(), b""
    return np.asarray(image, np.float32) / 255, b""
