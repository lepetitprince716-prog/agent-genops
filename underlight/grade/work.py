"""A grade as a whole, laid on a whole picture: the numbers, then a table from elsewhere, and only where it may."""
from __future__ import annotations

import os
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np

from ..circle.pixels import Pixels
from . import cube, numbers, rule

_AT_ONCE = 1 << 17
_HANDS = max(2, min(12, (os.cpu_count() or 4) - 2))


@dataclass(frozen=True)
class Grade:
    said: Mapping[str, float] = field(default_factory=dict)
    table: cube.Cube | None = None
    amount: float = 1.0

    @property
    def rests(self) -> bool:
        return numbers.rests(self.said) and not (self.table and self.amount)

    def of(self, colours: np.ndarray) -> np.ndarray:
        made = rule.graded(colours, self.said)
        if self.table and self.amount:
            made = made + (self.table.on(made) - made) * np.float32(self.amount)
        return made

    def on(self, colours: np.ndarray, share: np.ndarray | None = None) -> np.ndarray:
        """`share` says for every pixel how much of the new colour it takes."""
        if self.rests:
            return colours
        flat = colours.reshape(-1, 3)
        made, part = np.empty_like(flat), None if share is None else share.reshape(-1, 1)

        def do(start: int) -> None:
            rows = slice(start, start + _AT_ONCE)
            new = self.of(flat[rows])
            made[rows] = new if part is None else flat[rows] + (new - flat[rows]) * part[rows]

        with ThreadPoolExecutor(_HANDS) as hands:
            for _ in hands.map(do, range(0, len(flat), _AT_ONCE)):
                pass
        return made.reshape(colours.shape)

    def on_pixels(self, picture: Pixels, share: np.ndarray | None = None) -> Pixels:
        """The same file with other colours. Where nothing may change, every bit stays."""
        if self.rests or share is not None and not share.any():
            return picture
        changed = np.ones(picture.values.shape[:2], bool) if share is None else share > 0
        return picture.with_change(changed, self.on(picture.shares(), share))
