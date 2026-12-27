import numpy as np


def pairs(labels: np.ndarray, weight: np.ndarray, combine: np.ufunc):
    """Touching label pairs with a combined weight over their shared border."""
    lows, highs, weights = [], [], []
    for a, b, wa, wb in (
        (labels[1:], labels[:-1], weight[1:], weight[:-1]),
        (labels[:, 1:], labels[:, :-1], weight[:, 1:], weight[:, :-1]),
    ):
        border = (a != b) & (a > 0) & (b > 0)
        a, b = a[border], b[border]
        lows.append(np.minimum(a, b))
        highs.append(np.maximum(a, b))
        weights.append(np.minimum(wa[border], wb[border]))
    low, high = np.concatenate(lows).astype(np.int64), np.concatenate(highs).astype(np.int64)
    if not low.size:
        return low, high, np.empty(0, np.float32)
    key = low * (int(labels.max()) + 1) + high
    order = np.argsort(key, kind="stable")
    starts = np.flatnonzero(np.diff(key[order], prepend=-1))
    total = combine.reduceat(np.concatenate(weights)[order], starts)
    return low[order[starts]], high[order[starts]], total


def root(parent: list[int], node: int) -> int:
    while parent[node] != node:
        parent[node] = parent[parent[node]]
        node = parent[node]
    return node


def compact(labels: np.ndarray) -> np.ndarray:
    present = np.bincount(labels.ravel()) > 0
    present[0] = False
    return (np.cumsum(present) * present).astype(np.int32)[labels]
