"""The `.cube` every colour program reads and writes: a table of colours, with red running fastest."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import product

import numpy as np

MOST = 129
_NEAR, _FAR = 1e-6, 1e6
"""How close together and how far out the colours may lie that the ends of a table stand for. Beyond that no graphics card tells them apart."""


class NotACube(ValueError):
    pass


@dataclass(frozen=True, eq=False)
class Cube:
    """`table` is asked by blue, green and red, in this order. `low` and `high` are the colours its first and last entry stand for."""

    table: np.ndarray
    low: tuple[float, float, float] = (0, 0, 0)
    high: tuple[float, float, float] = (1, 1, 1)

    def on(self, colours: np.ndarray) -> np.ndarray:
        size = len(self.table)
        table, made = self.table.reshape(-1, 3).astype(np.float32), None
        first, sides = 0, []
        for row, low, high, step in zip(colours.reshape(-1, 3).T, self.low, self.high, (1, size, size * size)):
            at = np.clip((row - np.float32(low)) / np.float32(high - low), 0, 1) * np.float32(size - 1)
            cell = np.minimum(at.astype(np.int32), size - 2)
            first, share = first + cell * step, at - cell
            sides.append(((0, 1 - share), (step, share)))
        for (red, of_red), (green, of_green), (blue, of_blue) in product(*sides):
            part = table.take(first + (red + green + blue), 0) * (of_red * of_green * of_blue)[:, None]
            made = part if made is None else np.add(made, part, out=made)
        return np.clip(made, 0, 1).reshape(colours.shape)

    def halves(self) -> bytes:
        """The table for the graphics card: four half floats for a colour, in the order of a `.cube`."""
        full = np.ones((*self.table.shape[:3], 4), np.float16)
        full[..., :3] = np.clip(self.table, 0, 1)
        return full.tobytes()


def of(rule: Callable[[np.ndarray], np.ndarray], size: int = 65) -> Cube:
    steps = np.linspace(0, 1, size, dtype=np.float32)
    blue, green, red = np.meshgrid(steps, steps, steps, indexing="ij")
    return Cube(rule(np.stack([red, green, blue], -1)).astype(np.float32))


def written(cube: Cube, title: str) -> str:
    title = re.sub(r'["\r\n]', " ", title)
    lines = [f'TITLE "{title}"', f"LUT_3D_SIZE {len(cube.table)}"]
    return "\n".join([*lines, *("%.6f %.6f %.6f" % (*colour,) for colour in cube.table.reshape(-1, 3).tolist())]) + "\n"


def read(text: str) -> Cube:
    """A table with one line for each colour, or three curves of the older kind."""
    sizes: dict[str, int] = {}
    ends = {"DOMAIN_MIN": (0.0, 0.0, 0.0), "DOMAIN_MAX": (1.0, 1.0, 1.0)}
    rows: list[list[float]] = []
    try:
        for line in text.lstrip("\ufeff").splitlines():
            words = line.split("#")[0].split()
            if not words:
                continue
            if words[0] in ("LUT_3D_SIZE", "LUT_1D_SIZE"):
                sizes[words[0]] = int(words[1])
            elif words[0] in ends:
                ends[words[0]] = tuple(float(word) for word in words[1:4])
            elif words[0] in ("LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE"):
                ends = {"DOMAIN_MIN": (float(words[1]),) * 3, "DOMAIN_MAX": (float(words[2]),) * 3}
            elif re.match(r"[-+.\d]", words[0]):
                rows.append([float(word) for word in words[:3]])
        with np.errstate(over="ignore"):
            table, reach = np.array(rows, np.float32), np.array([*ends.values()], np.float32)
    except (ValueError, IndexError):
        raise NotACube from None
    if len(sizes) != 1 or table.ndim != 2 or table.shape[1:] != (3,) or not np.isfinite(table).all():
        raise NotACube
    if reach.shape != (2, 3) or not (np.abs(reach) < _FAR).all() or not (reach[1] - reach[0] > _NEAR).all():
        raise NotACube
    low, high = ends["DOMAIN_MIN"], ends["DOMAIN_MAX"]
    kind, size = next(iter(sizes.items()))
    if kind == "LUT_3D_SIZE":
        if not 2 <= size <= MOST or len(table) != size**3:
            raise NotACube
        return Cube(table.reshape(size, size, size, 3), low, high)
    if size < 2 or len(table) != size:
        raise NotACube
    steps = np.linspace(0, size - 1, 65)
    curves = [np.interp(steps, np.arange(size), table[:, axis]).astype(np.float32) for axis in range(3)]
    blue, green, red = np.meshgrid(curves[2], curves[1], curves[0], indexing="ij")
    return Cube(np.stack([red, green, blue], -1), low, high)
