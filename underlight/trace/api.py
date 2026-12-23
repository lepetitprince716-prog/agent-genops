from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Literal, get_args

import numpy as np
from scipy import ndimage as ndi

from .contours import calm_surface, clean_contours, find_contours, resize, working_shape
from .paper import disc, lift_marks
from .ridge import Scale
from .sheet import find_sheet, looks_like_paper, rim, straighten
from .strokes import recover_strokes
from .tone import drop_tone

Kind = Literal["drawn", "photo", "manga"]
Method = Literal["network", "classic"]
CONTOUR_WEIGHTS = "sk_model.pth"


def _picture(value: np.ndarray, name: str) -> np.ndarray:
    picture = np.asarray(value)
    if picture.ndim != 3 or picture.shape[2] != 3 or min(picture.shape[:2]) < 16:
        raise ValueError(f"{name} must be HxWx3 and at least 16 px on each side, got shape {picture.shape}")
    if not np.issubdtype(picture.dtype, np.floating):
        raise ValueError(f"{name} must hold floats in 0..1, got {picture.dtype}")
    if not np.isfinite(picture).all():
        raise ValueError(f"{name} contains NaN or infinity")
    return np.clip(picture, 0, 1).astype(np.float32)


def _share(value: float, name: str) -> float:
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1, got {value}")
    return float(value)


def method_for(kind: Kind, weights: str | Path | None = None) -> Method:
    """Which method `trace` will use for this kind and weights folder."""
    if kind == "manga" or weights is None or not (Path(weights) / CONTOUR_WEIGHTS).is_file():
        return "classic"
    return "network" if find_spec("torch") else "classic"


def _contours(rgb: np.ndarray, weights: Path, side: float, calm: bool) -> np.ndarray:
    from .net import contour_darkness

    small = np.clip(resize(rgb, working_shape(rgb.shape, side)), 0, 1)
    if calm:
        small = np.stack([calm_surface(small[..., i], 3, 0.002) for i in range(3)], axis=-1).clip(0, 1)
    return contour_darkness(small, weights / CONTOUR_WEIGHTS)


def _weigh(line: np.ndarray, weight: float) -> np.ndarray:
    change = 2 * weight - 1
    if change <= 0:
        return line ** (1 - 2 * change)
    thick = ndi.maximum_filter(line, footprint=disc(Scale.of(line.shape).px(1.4)))
    return line + change * (thick - line)


def trace(picture: np.ndarray, kind: Kind, detail: float = 0.5, weight: float = 0.5,
          weights: str | Path | None = None) -> np.ndarray:
    """Line coverage of a picture, HxW in 0..1.

    `weights` is a folder that may hold the contour network; without it a classic method is used.
    """
    if kind not in get_args(Kind):
        raise ValueError(f"kind must be one of {get_args(Kind)}, got {kind!r}")
    rgb = _picture(picture, "picture")
    detail, weight = _share(detail, "detail"), _share(weight, "weight")
    network = method_for(kind, weights) == "network"
    if kind == "manga":
        line = drop_tone(rgb, detail)
    elif kind == "drawn":
        guide = resize(_contours(rgb, Path(weights), 1024, calm=False), rgb.shape[:2]) if network else None
        line = recover_strokes(rgb, detail, guide)
    elif network:
        line = clean_contours(_contours(rgb, Path(weights), 1024 * 2 ** (detail - 0.5), calm=True), rgb.shape[:2], detail)
    else:
        line = find_contours(rgb, detail)
    return np.clip(_weigh(line, weight), 0, 1).astype(np.float32)


@dataclass(frozen=True)
class Drawing:
    """A person's own marks, taken off their paper. `marks` is straight-alpha RGBA; `cut_out` says that a sheet was found and laid straight."""

    marks: np.ndarray
    cut_out: bool

    @property
    def on_white(self) -> np.ndarray:
        cover = self.marks[..., 3:]
        return self.marks[..., :3] * cover + 1 - cover


def from_paper(scan: np.ndarray) -> Drawing | None:
    """The drawing on a scan or photo, straight and evenly lit. None for a picture that is no drawing on paper."""
    rgb = _picture(scan, "scan")
    found = find_sheet(rgb)
    if found is None and not looks_like_paper(rgb):
        return None
    if found:
        rgb = straighten(rgb, found)
    left, top, right, bottom = rim(rgb)
    rgb = rgb[top:rgb.shape[0] - bottom, left:rgb.shape[1] - right]
    return Drawing(lift(rgb), found is not None)


def lift(scan: np.ndarray, black: float = 0.12, white: float = 0.9) -> np.ndarray:
    """Marks on paper as straight-alpha RGBA with even lighting and no paper colour in the marks."""
    rgb = _picture(scan, "scan")
    if not 0 <= black < white <= 1:
        raise ValueError(f"need 0 <= black < white <= 1, got black={black}, white={white}")
    return lift_marks(rgb, black, white)


def ink(coverage: np.ndarray, colour: tuple[float, float, float] = (0.1, 0.1, 0.12)) -> np.ndarray:
    """Coverage as straight-alpha RGBA in one ink colour."""
    alpha = np.asarray(coverage, np.float32)
    tone = np.asarray(colour, np.float32)
    if alpha.ndim != 2 or not np.isfinite(alpha).all():
        raise ValueError(f"coverage must be a finite HxW array, got shape {alpha.shape}")
    if tone.shape != (3,) or not ((tone >= 0) & (tone <= 1)).all():
        raise ValueError(f"colour must be three numbers in 0..1, got {colour}")
    out = np.empty(alpha.shape + (4,), np.float32)
    out[..., :3] = tone
    out[..., 3] = np.clip(alpha, 0, 1)
    return out
