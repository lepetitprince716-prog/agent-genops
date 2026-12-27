"""Lines as strokes: one path along the middle of each, as wide as the pen was there."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

_SIDE = 3000
_BESIDE = 0.6
"""A bend that `_fewer` left out needs its handles no farther beside the straight way than this."""
_AROUND = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, -1), (-1, 1)]


def svg(cover: np.ndarray, ink: str = "#1a1a1f") -> str:
    height, width = cover.shape
    share = min(1.0, _SIDE / max(height, width))
    if share < 1:
        cover = np.asarray(Image.fromarray(cover.astype(np.float32)).resize((round(width * share), round(height * share)), Image.Resampling.BOX), np.float32)
    drawn = np.pad(cover > 0.4, 1)
    depth = ndi.distance_transform_edt(drawn)
    from ..keep import centreline

    middle = centreline(drawn)
    # Thinning leaves nothing of many round dots. Each keeps its deepest pixel.
    spots, count = ndi.label(drawn, np.ones((3, 3)))
    if (lost := np.setdiff1d(np.arange(1, count + 1), spots[middle])).size:
        middle[tuple(np.transpose(ndi.maximum_position(depth, spots, lost)))] = True
    paths = []
    for line in _walks(middle):
        points = np.array(line, float)
        radius = depth[tuple(np.array(line).T)]
        if len(line) < 3 and radius.max() < 1:
            continue
        for piece, wide in _by_width(points, radius):
            paths.append((wide / share, (piece[:, ::-1] - 0.5) / share))
    body = "\n".join(f'<path d="{_curve(points, _BESIDE / share)}" stroke-width="{wide:.2f}"/>' for wide, points in paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
            f'<g fill="none" stroke="{ink}" stroke-linecap="round" stroke-linejoin="round">\n{body}\n</g>\n</svg>\n')


def _walks(middle: np.ndarray) -> list[list[tuple[int, int]]]:
    """The middle lines, cut where they meet."""
    left = {(int(y), int(x)) for y, x in np.argwhere(middle)}
    near = {point: [(point[0] + dy, point[1] + dx) for dy, dx in _AROUND if (point[0] + dy, point[1] + dx) in left] for point in left}
    # A diagonal step beside a corner of two straight ones is the same way twice.
    for (y, x), others in near.items():
        near[y, x] = [(b, a) for b, a in others if b == y or a == x or not ((y, a) in left or (b, x) in left)]
    ends = [point for point, others in near.items() if len(others) != 2]
    walks, gone = [], set()

    def walk(start: tuple[int, int], step: tuple[int, int]) -> None:
        line, before, here = [start], start, step
        gone.add((start, step))
        while True:
            line.append(here)
            onward = [other for other in near[here] if other != before]
            if len(near[here]) != 2 or not onward or here == start:
                gone.add((here, before))
                break
            before, here = here, onward[0]
        seen.update(line[1:-1])
        walks.append(line)

    seen: set[tuple[int, int]] = set()
    for point in ends:
        if not near[point]:
            walks.append([point, point])
        for step in near[point]:
            if (point, step) not in gone:
                walk(point, step)
    seen.update(ends)
    for point in left:
        if point not in seen:
            seen.add(point)
            walk(point, near[point][0])
    return walks


def _by_width(points: np.ndarray, radius: np.ndarray) -> list[tuple[np.ndarray, float]]:
    """A stroke that swells becomes several, each of one width."""
    radius = ndi.gaussian_filter1d(radius, 3, mode="nearest")
    points = np.concatenate([points[:1], ndi.gaussian_filter1d(points, 1.2, axis=0, mode="nearest")[1:-1], points[-1:]])
    pieces, start = [], 0
    for place in range(1, len(points) + 1):
        if place == len(points) or place - start > 5 and abs(np.log(radius[place] / radius[start:place].mean())) > 0.22:
            pieces.append((_fewer(points[start:place + 1]), max(0.8, 2 * float(radius[start:place].mean()) - 0.6)))
            start = place
    return pieces


def _fewer(points: np.ndarray, off: float = 0.45) -> np.ndarray:
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        way = points[b] - points[a]
        long = np.hypot(*way)
        away = points[a + 1:b] - points[a]
        far = np.abs(way[0] * away[:, 1] - way[1] * away[:, 0]) / long if long > 1e-6 else np.hypot(*away.T)
        if far.max() > off:
            middle = a + 1 + int(far.argmax())
            keep.add(middle)
            stack += [(a, middle), (middle, b)]
    return points[sorted(keep)]


def _curve(points: np.ndarray, beside: float) -> str:
    """A soft curve through all points, after Catmull and Rom. Into a corner it goes straight."""
    if len(points) < 3:
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    padded = np.concatenate([points[:1], points, points[-1:]])
    way, onward = np.diff(points, axis=0), padded[2:] - padded[:-2]
    one, two = points[:-1] + _handles(onward[:-1], way, beside), points[1:] - _handles(onward[1:], way, beside)
    said = [f"M{points[0][0]:.1f} {points[0][1]:.1f}"]
    for each in np.concatenate([one, two, points[1:]], 1).tolist():
        said.append("C" + " ".join(f"{value:.1f}" for value in each))
    return "".join(said)


def _handles(onward: np.ndarray, way: np.ndarray, beside: float) -> np.ndarray:
    """A sixth of the way from the point before to the point after. Beside a short way that of a long one would swing out, so none goes past a third of its own."""
    long, far = (np.maximum(np.hypot(*one.T), 1e-6) for one in (way, onward))
    aside = np.maximum(np.abs(way[:, 0] * onward[:, 1] - way[:, 1] * onward[:, 0]) / long, 1e-6)
    share = np.minimum(np.minimum(1 / 6, long / far / 3), beside / aside)
    return onward * np.where((onward * way).sum(1) > 0, share, 0)[:, None]
