import numpy as np
from scipy import ndimage

from .checks import coverage, scale
from .closing import bridges
from .graph import compact, pairs, root


def regions(
    lines: np.ndarray, gap: float | None = None, smallest: float | None = None
) -> np.ndarray:
    """Split line art into closed areas; labels start at 1 and cover every pixel.

    ``gap`` is the widest opening in a line, in pixels, that is treated as closed.
    ``smallest`` is the area in pixels below which an area joins its neighbour.
    """
    lines = coverage(lines, "lines")
    size = scale(lines.shape)
    gap = 10.0 * max(size, 0.6) if gap is None else float(gap)
    smallest = 16.0 * max(size, 0.6) ** 2 if smallest is None else float(smallest)
    if gap < 0 or smallest < 0:
        raise ValueError("gap and smallest must not be negative")

    ink = ink_of(lines, size)
    if not ink.any():
        return np.ones(lines.shape, np.int32)
    wall = ink | bridges(ink, gap, size)
    if wall.all():
        return np.ones(lines.shape, np.int32)
    room = ndimage.distance_transform_edt(~wall).astype(np.float32)
    labels = _areas(room, gap)
    nearest = ndimage.distance_transform_edt(
        labels == 0, return_distances=False, return_indices=True
    )
    labels = labels[nearest[0], nearest[1]]
    return _absorb(labels, lines, room > 0, smallest)


def ink_of(lines: np.ndarray, size: float) -> np.ndarray:
    span = 2 * int(round(6 * size)) + 5
    ground = ndimage.uniform_filter(ndimage.minimum_filter(lines, 3), span)
    ground = np.minimum(ground, 0.35)
    ink = lines - ground > 0.3 * (1 - ground)
    groups, count = ndimage.label(ink, np.ones((3, 3)))
    if not count:
        return ink
    reach = np.array(
        [max(s.stop - s.start for s in box) for box in ndimage.find_objects(groups)]
    )
    keep = np.concatenate([[False], reach >= max(3.0, 5 * size)])
    return keep[groups]


def _areas(room: np.ndarray, gap: float) -> np.ndarray:
    """Basins of the distance map, joined unless a passage pinches to ``gap`` or less.

    A pinch only counts when both sides open up well beyond it, so tapering strands stay whole.
    """
    height, width = room.shape
    open_ = room > 0
    best = room.copy()
    target = np.arange(room.size, dtype=np.int32).reshape(room.shape)
    own = target.copy()
    views = (
        (np.s_[1:, :], np.s_[:-1, :]),
        (np.s_[:-1, :], np.s_[1:, :]),
        (np.s_[:, 1:], np.s_[:, :-1]),
        (np.s_[:, :-1], np.s_[:, 1:]),
    )
    for here, there in views:
        other = room[there]
        higher = (other > best[here]) | ((other == best[here]) & (own[there] > target[here]))
        higher &= open_[here]
        best[here][higher] = other[higher]
        target[here][higher] = own[there][higher]
    chain = target.ravel()
    while True:
        jumped = chain[chain]
        if np.array_equal(jumped, chain):
            break
        chain = jumped
    chain = np.where(open_.ravel(), chain, -1)
    peaks = np.flatnonzero(chain == own.ravel())
    index = np.zeros(room.size + 1, np.int32)
    index[peaks] = np.arange(1, peaks.size + 1)
    basins = index[chain].reshape(height, width)

    top = [0.0, *room.ravel()[peaks].tolist()]
    parent = list(range(len(top)))
    low, high, saddle = pairs(basins, room, np.maximum)
    order = np.argsort(-saddle, kind="stable")
    for a, b, pass_ in zip(low[order].tolist(), high[order].tolist(), saddle[order].tolist()):
        a, b = root(parent, a), root(parent, b)
        if a == b:
            continue
        # The distance map reads half a pixel wide on each side of an opening.
        if 2 * pass_ - 1 > gap or 1.6 * pass_ + 0.5 >= min(top[a], top[b]):
            parent[b] = a
            top[a] = max(top[a], top[b])
    return compact(np.array([root(parent, node) for node in range(len(parent))])[basins])


def _absorb(labels: np.ndarray, lines: np.ndarray, open_: np.ndarray, smallest: float) -> np.ndarray:
    count = int(labels.max()) + 1
    clear = np.bincount(labels[open_], minlength=count).astype(float)
    if (clear[1:] >= smallest).all():
        return labels
    low, high, bond = pairs(labels, 1.02 - lines, np.add)
    around: list[dict[int, float]] = [{} for _ in range(count)]
    for a, b, strength in zip(low.tolist(), high.tolist(), bond.tolist()):
        around[a][b] = around[b][a] = strength
    parent = list(range(count))
    for speck in (np.argsort(clear[1:], kind="stable") + 1).tolist():
        if clear[speck] >= smallest:
            break
        ties: dict[int, float] = {}
        for other, strength in around[speck].items():
            other = root(parent, other)
            if other != speck:
                ties[other] = ties.get(other, 0.0) + strength
        if parent[speck] != speck or not ties:
            continue
        home = max(ties, key=ties.__getitem__)
        parent[speck] = home
        clear[home] += clear[speck]
        for other, strength in ties.items():
            if other != home:
                around[home][other] = around[home].get(other, 0.0) + strength
    return compact(np.array([root(parent, node) for node in range(count)])[labels])
