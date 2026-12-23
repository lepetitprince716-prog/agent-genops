import heapq

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from .aligning import moved, offset
from .checks import coverage, label_map, picture, scale
from .colour import oklab
from .graph import compact, pairs, root

_APART = 0.09
_APART_LARGE = 0.055
_LARGE = 0.01
_KINDS = 40


def split(
    labels: np.ndarray, guide: np.ndarray, lines: np.ndarray | None = None, shaded: bool = True
) -> np.ndarray:
    """Divide regions in which the guide shows different materials meeting at a crisp edge.

    Meant for colour changes that were never drawn as a line, such as a white tail tip.
    Shadows and soft gradients do not divide a region. Without ``shaded`` a darker tone is another material.
    """
    labels = label_map(labels)
    guide = picture(guide, "guide", labels.shape)
    if lines is not None:
        lines = coverage(lines, "lines", labels.shape)
    size = max(scale(labels.shape), 0.5)
    labels = np.unique(labels, return_inverse=True)[1].reshape(labels.shape).astype(np.int32) + 1

    edge = np.zeros(labels.shape, bool)
    edge[1:] |= labels[1:] != labels[:-1]
    edge[:, 1:] |= labels[:, 1:] != labels[:, :-1]
    dy, dx = offset(edge if lines is None else lines > 0.5, guide)
    guide = moved(guide, -dy, -dx)

    surface = _surface(guide, labels, edge, size, 0.3 if shaded else 0.8)
    kind = _materials(surface)
    parts = ndimage.median_filter(kind, 2 * int(round(1.5 * size)) + 1)
    parts = _without_fringes(labels, _patches(labels, parts), size)
    return _join(labels, parts, surface, size)


def _surface(guide: np.ndarray, labels: np.ndarray, edge: np.ndarray, size: float, light: float) -> np.ndarray:
    """Guide colours with ink and region borders covered by the nearest clean colour inside."""
    tone = guide.mean(2)
    span = 2 * int(round(5 * size)) + 3
    groove = ndimage.grey_closing(tone, (span, span)) - tone
    place = oklab(guide)
    # Ink is dark or dull; a vivid spot such as an iris is paint however small it is.
    vivid = (place[..., 0] > 0.45) & (np.hypot(place[..., 1], place[..., 2]) > 0.08)
    clean = (groove < 0.05) | vivid
    if edge.any():
        clean &= ndimage.distance_transform_edt(~edge) > 1.5 * size
    place = place * np.array([light, 1.0, 1.0], np.float32)
    if clean.all():
        return place
    if not clean.any():
        return np.zeros_like(place)
    row, column = ndimage.distance_transform_edt(
        ~clean, return_distances=False, return_indices=True
    )
    filled = place[row, column]
    stray = labels[row, column] != labels
    if stray.any():
        count = int(labels.max()) + 1
        ids, weight = labels.ravel(), (~stray).ravel().astype(float)
        total = np.maximum(np.bincount(ids, weight, count), 1e-9)
        mean = np.stack(
            [np.bincount(ids, filled[..., c].ravel() * weight, count) / total for c in range(3)], 1
        )
        filled[stray] = mean[labels[stray]]
    return filled


def _materials(surface: np.ndarray) -> np.ndarray:
    points = surface.reshape(-1, 3)
    cells = np.rint(points / 0.015).astype(np.int64) + 512
    _, first, where, mass = np.unique(
        cells @ np.array([1 << 20, 1 << 10, 1]),
        return_index=True, return_inverse=True, return_counts=True,
    )
    colours = points[first]
    left = mass.astype(float)
    leads: list[int] = []
    while len(leads) < _KINDS and left.max() > 1e-4 * len(points):
        leads.append(int(left.argmax()))
        left[np.linalg.norm(colours - colours[leads[-1]], axis=1) < 0.4 * _APART] = 0
    away = np.linalg.norm(colours[:, None] - colours[leads], axis=2)
    return away.argmin(1).astype(np.uint8)[where.reshape(-1)].reshape(surface.shape[:2])


def _patches(labels: np.ndarray, kind: np.ndarray) -> np.ndarray:
    """Connected pieces that share both region and material."""
    height, width = labels.shape
    index = np.arange(labels.size, dtype=np.int64).reshape(labels.shape)
    links = []
    for here, there in ((np.s_[1:, :], np.s_[:-1, :]), (np.s_[:, 1:], np.s_[:, :-1])):
        same = (labels[here] == labels[there]) & (kind[here] == kind[there])
        links.append((index[here][same], index[there][same]))
    a, b = (np.concatenate(side) for side in zip(*links))
    graph = coo_matrix((np.ones(a.size, bool), (a, b)), (labels.size, labels.size))
    return connected_components(graph, directed=False)[1].reshape(height, width) + 1


def _without_fringes(labels: np.ndarray, parts: np.ndarray, size: float) -> np.ndarray:
    """A blurred edge gives a thin band of mixed colour. It would tie the two materials together, so each side takes its half."""
    seam = np.zeros(labels.shape, bool)
    down, across = parts[1:] != parts[:-1], parts[:, 1:] != parts[:, :-1]
    seam[1:] |= down
    seam[:-1] |= down
    seam[:, 1:] |= across
    seam[:, :-1] |= across
    if not seam.any():
        return parts
    depth = np.zeros(int(parts.max()) + 1)
    np.maximum.at(depth, parts.ravel(), ndimage.distance_transform_edt(~seam).ravel())
    thin = (depth < 2.2 * size)[parts]
    if not thin.any() or thin.all():
        return parts
    row, column = ndimage.distance_transform_edt(thin, return_distances=False, return_indices=True)
    same = labels[row, column] == labels
    return _patches(labels, np.where(thin & same, parts[row, column], parts))


def _join(labels: np.ndarray, parts: np.ndarray, surface: np.ndarray, size: float) -> np.ndarray:
    count = int(parts.max()) + 1
    area = np.bincount(parts.ravel(), minlength=count).astype(float)
    owner = np.zeros(count, np.int64)
    owner[parts.ravel()] = labels.ravel()
    tint = np.stack(
        [np.bincount(parts.ravel(), surface[..., c].ravel(), count) for c in range(3)], 1
    ) / np.maximum(area, 1)[:, None]

    reach = int(round(2.5 * size)) + 1
    step = np.zeros(labels.shape, np.float32)
    for axis in (0, 1):
        ahead = np.take(surface, np.arange(reach, surface.shape[axis] + reach), axis, mode="clip")
        behind = np.take(surface, np.arange(-reach, surface.shape[axis] - reach), axis, mode="clip")
        step = np.maximum(step, np.linalg.norm(ahead - behind, axis=2))
    low, high, total = pairs(parts, step, np.add)
    _, _, length = pairs(parts, np.ones_like(step), np.add)
    inside = owner[low] == owner[high]
    low, high, length = low[inside], high[inside], length[inside]

    parent = list(range(count))
    rows = list(zip(low.tolist(), high.tolist()))
    around: list[dict[int, tuple[float, int]]] = [{} for _ in range(count)]
    for (a, b), sharp, long in zip(rows, total[inside].tolist(), length.tolist()):
        around[a][b] = around[b][a] = (sharp, long)

    def unite(a: int, b: int) -> None:
        whole = area[a] + area[b]
        tint[a] = (tint[a] * area[a] + tint[b] * area[b]) / whole
        area[a] = whole
        parent[b] = a

    def alike(a: int, b: int) -> bool:
        apart, sharp = float(np.linalg.norm(tint[a] - tint[b])), around[a][b][0] / around[a][b][1]
        if min(area[a], area[b]) > _LARGE * labels.size and sharp > 0.7 * apart:
            return apart < _APART_LARGE
        return apart < _APART or sharp < 0.6 * apart and apart < 1.4 * _APART

    # The softest border goes first, and what two pieces share with a third is weighed together.
    waiting = [(sharp / long, a, b) for (a, b), sharp, long in zip(rows, total[inside].tolist(), length.tolist())]
    heapq.heapify(waiting)
    while waiting:
        soft, a, b = heapq.heappop(waiting)
        if parent[a] != a or parent[b] != b or abs(around[a][b][0] / around[a][b][1] - soft) > 1e-9 or not alike(a, b):
            continue
        if len(around[a]) < len(around[b]):
            a, b = b, a
        unite(a, b)
        del around[a][b]
        for other, (sharp, long) in around[b].items():
            if other == a:
                continue
            before = around[a].get(other, (0.0, 0))
            around[a][other] = around[other][a] = joined = (before[0] + sharp, before[1] + long)
            del around[other][b]
            heapq.heappush(waiting, (joined[0] / joined[1], *sorted((a, other))))
    # Thin fringes come from blur along an edge, not from a painted shape.
    depth = np.zeros(count)
    merged = np.array([root(parent, node) for node in range(count)])
    whole = merged[parts]
    seam = np.zeros(labels.shape, bool)
    seam[1:] |= whole[1:] != whole[:-1]
    seam[:, 1:] |= whole[:, 1:] != whole[:, :-1]
    if seam.any():
        np.maximum.at(depth, whole.ravel(), ndimage.distance_transform_edt(~seam).ravel())
    small = (area < 40 * size**2) | (depth < 2.2 * size)
    for a, b in sorted(rows, key=lambda row: min(area[row[0]], area[row[1]])):
        a, b = root(parent, a), root(parent, b)
        if a != b and (small[a] or small[b]):
            if small[a]:
                a, b = b, a
            unite(a, b)
    return compact(np.array([root(parent, node) for node in range(count)])[parts])
