from __future__ import annotations

import numpy as np


def _table(first: bool) -> np.ndarray:
    codes = np.arange(256)
    n, ne, e, se, s, sw, w, nw = ((codes >> bit) & 1 for bit in range(8))
    ring = np.stack([n, ne, e, se, s, sw, w, nw, n])
    count = ring[:8].sum(axis=0)
    turns = ((ring[:8] == 0) & (ring[1:] == 1)).sum(axis=0)
    if first:
        sides = (n * e * s == 0) & (e * s * w == 0)
    else:
        sides = (n * e * w == 0) & (n * s * w == 0)
    return (count >= 2) & (count <= 6) & (turns == 1) & sides


_TABLES = (_table(True), _table(False))


def centreline(mask: np.ndarray) -> np.ndarray:
    """One pixel wide, 8-connected centre of a mask, after Zhang and Suen 1984."""
    padded = np.pad(mask, 1).astype(np.uint8, order="C")
    stride = padded.shape[1]
    ring = np.array([-stride, -stride + 1, 1, stride + 1, stride, stride - 1, -1, -stride - 1])
    flat = padded.ravel()
    alive = np.flatnonzero(flat)
    while True:
        removed = 0
        for table in _TABLES:
            code = np.zeros(alive.size, np.uint8)
            for bit, offset in enumerate(ring):
                code |= flat[alive + offset] << bit
            gone = table[code]
            flat[alive[gone]] = 0
            alive = alive[~gone]
            removed += int(gone.sum())
        if removed == 0:
            return padded[1:-1, 1:-1].astype(bool)
