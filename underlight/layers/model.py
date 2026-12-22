from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Union

import numpy as np

from .blend import PASS_THROUGH, PSD_KEYS

MAX_SIDE = 30000
MAX_OFFSET = 300000
MAX_NAME = 255


class PsdError(ValueError):
    """The file is not a PSD this package can read, or it is damaged."""


def _checked_name(name: str) -> str:
    if not isinstance(name, str):
        raise TypeError("a layer name must be a string")
    if "\0" in name:
        raise ValueError("a layer name cannot contain a null character")
    try:
        units = len(name.encode("utf-16-be")) // 2
    except UnicodeEncodeError as error:
        raise ValueError("a layer name contains a broken Unicode character") from error
    if units > MAX_NAME:
        raise ValueError(f"a layer name can have at most {MAX_NAME} characters, got {units}")
    return name


def _checked_opacity(opacity: float) -> float:
    value = float(opacity)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"opacity must be between 0 and 1, got {opacity}")
    return value


def _checked_offset(value: int, axis: str) -> int:
    if not math.isfinite(value) or int(value) != value:
        raise ValueError(f"{axis} must be a whole number of pixels, got {value}")
    if abs(value) > MAX_OFFSET:
        raise ValueError(f"{axis} is too far from the canvas: {value}")
    return int(value)


def _as_rgba8(pixels: np.ndarray) -> np.ndarray:
    array = np.asarray(pixels)
    if array.ndim != 3 or array.shape[2] != 4:
        raise ValueError(f"layer pixels must be height x width x 4, got shape {array.shape}")
    if array.dtype == np.uint8:
        result = array.view()
    elif np.issubdtype(array.dtype, np.floating):
        if array.size:
            low, high = float(array.min()), float(array.max())
            if not (math.isfinite(low) and math.isfinite(high)):
                raise ValueError("layer pixels contain NaN or infinity")
            if low < -0.5 or high > 1.5:
                raise ValueError(f"float layer pixels must be in 0..1, got {low:g}..{high:g}")
        result = np.empty(array.shape, np.uint8)
        for start in range(0, len(array), 256):
            block = np.clip(array[start : start + 256], 0, 1)
            result[start : start + 256] = np.rint(block * 255)
    else:
        raise TypeError(f"layer pixels must be uint8 or float, got {array.dtype}")
    result.flags.writeable = False
    return result


@dataclass(frozen=True, eq=False)
class Layer:
    """A raster layer. Pixels are straight-alpha RGBA and are kept as uint8."""

    name: str
    pixels: np.ndarray
    x: int = 0
    y: int = 0
    blend: str = "normal"
    opacity: float = 1.0
    visible: bool = True
    clipped: bool = False
    locked: bool = False

    def __post_init__(self) -> None:
        if self.blend not in PSD_KEYS:
            raise ValueError(f"unknown blend mode {self.blend!r}; use one of {', '.join(PSD_KEYS)}")
        object.__setattr__(self, "name", _checked_name(self.name))
        object.__setattr__(self, "pixels", _as_rgba8(self.pixels))
        object.__setattr__(self, "x", _checked_offset(self.x, "x"))
        object.__setattr__(self, "y", _checked_offset(self.y, "y"))
        object.__setattr__(self, "opacity", _checked_opacity(self.opacity))


@dataclass(frozen=True, eq=False)
class Group:
    """A folder of layers. Children are listed from the bottom up."""

    name: str
    children: Sequence[Node]
    opacity: float = 1.0
    visible: bool = True
    open: bool = True
    blend: str = PASS_THROUGH
    clipped: bool = False

    def __post_init__(self) -> None:
        if self.blend != PASS_THROUGH and self.blend not in PSD_KEYS:
            raise ValueError(f"unknown blend mode {self.blend!r}")
        object.__setattr__(self, "name", _checked_name(self.name))
        object.__setattr__(self, "children", checked_nodes(self.children))
        object.__setattr__(self, "opacity", _checked_opacity(self.opacity))


Node = Union[Layer, Group]


@dataclass(frozen=True)
class Remark:
    """What happened to one layer; `layer` is its path, such as "Colour / Text"."""

    layer: str
    reason: str


@dataclass(frozen=True, eq=False)
class Document:
    """A picture of `size` (width, height). Layers are listed from the bottom up.

    `skipped` names layers that are absent from `layers`; `notes` names layers
    that are present but were simplified.
    """

    size: tuple[int, int]
    dpi: float
    layers: Sequence[Node]
    skipped: tuple[Remark, ...] = ()
    notes: tuple[Remark, ...] = ()
    icc: bytes | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "size", checked_size(self.size))
        object.__setattr__(self, "layers", checked_nodes(self.layers))


def checked_nodes(nodes: Iterable[Node]) -> tuple[Node, ...]:
    result = tuple(nodes)
    for node in result:
        if not isinstance(node, (Layer, Group)):
            raise TypeError(f"expected Layer or Group, got {type(node).__name__}")
    if result and result[0].clipped:
        raise ValueError(f"{result[0].name!r} is clipped but there is no layer below it to clip to")
    return result


def checked_size(size: tuple[int, int]) -> tuple[int, int]:
    width, height = size
    if int(width) != width or int(height) != height or width < 1 or height < 1:
        raise ValueError(f"size must be (width, height) in whole pixels, got {size}")
    if max(width, height) > MAX_SIDE:
        raise ValueError(f"PSD allows at most {MAX_SIDE} pixels per side, got {width} x {height}")
    return int(width), int(height)


def clip_runs(nodes: Sequence[Node]) -> Iterator[tuple[Node, list[Node]]]:
    start = 0
    while start < len(nodes):
        end = start + 1
        while end < len(nodes) and nodes[end].clipped:
            end += 1
        yield nodes[start], list(nodes[start + 1 : end])
        start = end
