"""Finds the sheet of paper in a photo or scan and lays it straight."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from ..keep import in_one_colour
from .paper import paper_colour, paper_light

_SIDE = 480
_SAMPLES = 96
_LEAN = 32
_CONTRAST = 0.02
_STEADY = 0.85
_LEAST = 0.15
_SCAN = 0.035
_INSET = 0.004


@dataclass(frozen=True)
class Sheet:
    """Corners of the paper in pixels, clockwise from the top left."""

    corners: np.ndarray

    @property
    def upright(self) -> bool:
        """Whether the sheet lies so straight that cutting it out is enough. Turning it would soften the marks."""
        left, top, right, bottom = self.box
        square = np.array([[left, top], [right, top], [right, bottom], [left, bottom]], float)
        return bool(np.abs(self.corners - square).max() < 0.006 * max(right - left, bottom - top))

    @property
    def box(self) -> tuple[int, int, int, int]:
        x, y = self.corners.T
        return round((x[0] + x[3]) / 2), round((y[0] + y[1]) / 2), round((x[1] + x[2]) / 2), round((y[2] + y[3]) / 2)


def small(rgb: np.ndarray, side: int) -> np.ndarray:
    height, width = rgb.shape[:2]
    share = min(1.0, side / max(height, width))
    step = max(1, int(0.5 / share))
    image = Image.fromarray((np.clip(rgb[::step, ::step], 0, 1) * 255 + 0.5).astype(np.uint8))
    image = image.resize((max(16, round(width * share)), max(16, round(height * share))), Image.Resampling.BOX)
    return np.asarray(image, np.float32) / 255


def is_old_photo(rgb: np.ndarray) -> bool:
    """A photograph that has yellowed: one brown all over, with broad greys in it."""
    view = small(rgb, _SIDE)
    tint = paper_colour(view)
    if np.ptp(tint) < 0.2 or not in_one_colour(rgb):
        return False
    darkest = (view / (tint * paper_light(view, tint)[..., None])).min(2)
    return bool(_broad(darkest) > 0.1)


def _broad(darkest: np.ndarray) -> float:
    return ndi.binary_opening((darkest > 0.28) & (darkest < 0.78), iterations=3).mean()


def looks_like_paper(rgb: np.ndarray) -> bool:
    """Whether the picture is one bare ground with marks on it, as a drawing has and a painting or photograph has not."""
    view = small(rgb, _SIDE)
    tint = paper_colour(view)
    even = view / (tint * paper_light(view, tint)[..., None])
    bare = (even.min(2) > 0.86) & (np.ptp(even, axis=2) < 0.1)
    light = float(np.percentile(view.max(2), 90))
    if bare.mean() <= 0.4 or light <= 0.35 or np.ptp(tint) >= 0.45:
        return False
    if 0.2 < np.ptp(tint) < 0.35 and tint[0] > tint[1] > tint[2]:
        return True  # aged or toned paper, often under broad chalk
    return bool(_broad(even.min(2)) < 0.1 and (np.ptp(even, axis=2) > 0.18).mean() < 0.17)


def find_sheet(rgb: np.ndarray) -> Sheet | None:
    """The paper, or None when no edge of it shows."""
    view = small(rgb, _SIDE)
    height, width = view.shape[:2]
    ground = _without_marks(view)
    across = _lines(ground)
    down = _lines(ground.transpose(1, 0, 2))
    tries = []
    for left, right in _pairs(across, width):
        for top, bottom in _pairs(down, height):
            corners = np.array([_meet(left, top), _meet(right, top), _meet(right, bottom), _meet(left, bottom)])
            if score := _score(corners, (left, top, right, bottom), width, height):
                tries.append((score, corners))
    tries.sort(key=lambda one: -one[0])
    found = next((corners for _, corners in tries[:40] if _lies_on_something(ground, corners)), None)
    if found is None:
        return None
    share = max(rgb.shape[:2]) / max(height, width)
    corners = _sharpened(rgb, (found + 0.5) * share, share)
    x, y = corners.T
    corners = np.stack([x.clip(0, rgb.shape[1]), y.clip(0, rgb.shape[0])], 1)
    sheet = Sheet(corners)
    return sheet if looks_like_paper(straighten(small(rgb, _SIDE), Sheet(corners / share))) else None


def straighten(rgb: np.ndarray, sheet: Sheet) -> np.ndarray:
    """The paper alone, seen from straight above."""
    left, top, right, bottom = sheet.box
    if sheet.upright:
        inset = round(_INSET * min(right - left, bottom - top))
        return rgb[max(top + inset, 0):bottom - inset, max(left + inset, 0):right - inset].copy()
    width, height = _true_size(sheet.corners, rgb.shape)
    middle = sheet.corners.mean(0)
    corners = middle + (sheet.corners - middle) * (1 - 2 * _INSET)
    turn = _homography(np.array([[0, 0], [width, 0], [width, height], [0, height]], float), corners)
    out = np.empty((height, width, rgb.shape[2]), rgb.dtype)
    planes = [ndi.spline_filter(rgb[..., channel], 3, np.float32, "nearest") for channel in range(rgb.shape[2])]
    x = np.arange(width) + 0.5
    for start in range(0, height, 256):
        y = np.arange(start, min(start + 256, height)) + 0.5
        points = np.stack([np.broadcast_to(x, (len(y), width)), np.broadcast_to(y[:, None], (len(y), width)), np.ones((len(y), width))], -1) @ turn.T
        places = [points[..., 1] / points[..., 2] - 0.5, points[..., 0] / points[..., 2] - 0.5]
        for channel, plane in enumerate(planes):
            out[start:start + len(y), :, channel] = ndi.map_coordinates(plane, places, order=3, mode="nearest", prefilter=False).clip(0, 1)
    return out


def rim(rgb: np.ndarray) -> tuple[int, int, int, int]:
    """How much of each side, left, top, right and bottom, still shows what the sheet lay on."""
    view = small(rgb, 1600)
    share = rgb.shape[0] / view.shape[0]

    def strip(rows: np.ndarray) -> int:
        most = max(4, round(0.03 * len(rows)))
        paper = np.median(rows[most:2 * most], axis=0)
        other = (np.abs(rows[:most] - paper).max(2) > 0.035).mean(1) > 0.7
        return int(np.flatnonzero(other)[-1] + 2) if other.any() and not other.all() else 0

    turned = view.transpose(1, 0, 2)
    return tuple(int(np.ceil(count * share)) for count in (strip(turned), strip(view), strip(turned[::-1]), strip(view[::-1])))


def _without_marks(view: np.ndarray) -> np.ndarray:
    return np.stack([ndi.grey_closing(view[..., channel], (7, 7)) for channel in range(3)], -1)


@dataclass(frozen=True)
class _Line:
    """x = start + lean * y for a side that runs down. `change` and `loud` are running sums of what happens across it."""

    start: float
    lean: float
    change: np.ndarray | None = None
    loud: np.ndarray | None = None

    def at(self, along: float) -> float:
        return self.start + self.lean * along


def _lines(ground: np.ndarray) -> list[_Line]:
    """The best lines that run from the top to the bottom, by how steadily the colour changes across them."""
    height, width = ground.shape[:2]
    along = np.linspace(0, height - 1, _SAMPLES)
    leans = np.tan(np.deg2rad(np.arange(-_LEAN, _LEAN + 0.5, 0.75)))
    starts = np.arange(-0.35 * width, 1.35 * width, 1.0)
    found: list[tuple[float, float, float, np.ndarray, np.ndarray]] = []
    rows = np.rint(along).astype(int)
    for lean in leans:
        x = starts[:, None] + lean * (along - height / 2)
        inside = (x >= 3) & (x < width - 3)
        columns = x.round().astype(int)

        def beside(step: int) -> np.ndarray:
            return ground[rows, (columns + step).clip(0, width - 1)]

        # The edge of a sheet is a step. What goes on changing on both sides of it is a shadow or a fold.
        near, far = (beside(2), beside(-2)), (beside(6), beside(-6))
        change = (near[0] - near[1] - 0.5 * (far[0] - near[0] + near[1] - far[1])) * inside[..., None]
        loud = np.linalg.norm(change, axis=2)
        window = _SAMPLES * 2 // 5
        run = np.cumsum(np.pad(change, ((0, 0), (1, 0), (0, 0))), 1)
        noise = np.cumsum(np.pad(loud, ((0, 0), (1, 0))), 1)
        net = np.linalg.norm(run[:, window:] - run[:, :-window], axis=2)
        steady = net / (noise[:, window:] - noise[:, :-window] + 0.02 * window)
        # Two crossing lines share their best stretch. The whole length tells which one is the edge.
        whole = np.linalg.norm(run[:, -1], axis=1) / _SAMPLES
        score = (net / window * (steady > 0.6)).max(1) * (0.3 + whole / (noise[:, -1] / _SAMPLES + 0.01))
        for place in np.flatnonzero((score > _CONTRAST) & (score >= ndi.maximum_filter1d(score, 9))):
            found.append((float(score[place]), float(starts[place] - lean * height / 2), float(lean), run[place], noise[place]))
    found.sort(key=lambda line: -line[0])
    kept: list[_Line] = []
    for _, start, lean, run, noise in found:
        ends = np.array([start, start + lean * height])
        if all(np.abs(ends - [line.at(0), line.at(height)]).max() > 7 for line in kept):
            kept.append(_Line(start, lean, run / _SAMPLES * height, noise / _SAMPLES * height))
        if len(kept) == 16:
            break
    return kept


def _pairs(lines: list[_Line], width: int) -> list[tuple[_Line, _Line]]:
    """Two opposite sides. The rim of the picture may stand for a side that lies outside of it."""
    rims = [_Line(0.0, 0.0), _Line(float(width - 1), 0.0)]
    pairs = [(a, b) for a in (*lines, rims[0]) for b in (*lines, rims[1]) if b.at(0) - a.at(0) > 0.2 * width]
    return [(a, b) for a, b in pairs if abs(a.lean - b.lean) < 0.5]


def _meet(side: _Line, level: _Line) -> tuple[float, float]:
    y = (level.start + level.lean * side.start) / (1 - level.lean * side.lean)
    return side.at(y), y


def _score(corners: np.ndarray, sides: tuple[_Line, _Line, _Line, _Line], width: int, height: int) -> float:
    x, y = corners.T
    if x.min() < -0.03 * width or y.min() < -0.03 * height or x.max() > 1.03 * width or y.max() > 1.03 * height:
        return 0.0
    area = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / (width * height)
    if area < _LEAST:
        return 0.0
    steps = np.roll(corners, -1, 0) - corners
    lengths = np.hypot(*steps.T)
    turn = steps[:, 0] * np.roll(steps[:, 1], -1) - steps[:, 1] * np.roll(steps[:, 0], -1)
    if (turn / (lengths * np.roll(lengths, -1)) < 0.7).any():
        return 0.0
    total = 0.0
    seen = [side for side in sides if side.change is not None]
    # Where the picture's rim cuts the sheet off it is a scan, and a scan lies straight.
    if len(seen) < 2 or len(seen) < 4 and max(abs(side.lean) for side in seen) > _SCAN:
        return 0.0
    for side, (one, two), long in zip(sides, ((0, 3), (0, 1), (1, 2), (3, 2)), (height, width, height, width)):
        if side.change is None:
            continue
        axis = 1 if long == height and side in (sides[0], sides[2]) else 0
        begin, end = sorted((corners[one, axis], corners[two, axis]))
        first, last = (round(min(max(value / long, 0), 1) * _SAMPLES) for value in (begin, end))
        if last - first < 8:
            return 0.0
        span = (last - first) / _SAMPLES * long
        net = float(np.linalg.norm(side.change[last] - side.change[first]))
        loud = float(side.loud[last] - side.loud[first])
        if net / span < _CONTRAST or net / (loud + 1e-6) < _STEADY:
            return 0.0
        total += min(net / span, 0.3) ** 0.5 * (net / loud) ** 3
    return total * area**0.15


def _lies_on_something(ground: np.ndarray, corners: np.ndarray) -> bool:
    """What surrounds a sheet is not the same paper again. Around a large dark shape in a drawing it is."""
    height, width = ground.shape[:2]
    y, x = np.mgrid[0:height, 0:width]
    depth = np.full((height, width), np.inf)
    for (ax, ay), (bx, by) in zip(corners, np.roll(corners, -1, 0)):
        depth = np.minimum(depth, ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / np.hypot(bx - ax, by - ay))
    inside, outside = ground[depth > 4], ground[depth < -4]
    if len(outside) < 40:
        return True
    light = inside.sum(1)
    paper = np.median(inside[light >= np.median(light)], axis=0)
    if paper.sum() < 0.6 * np.median(outside.sum(1)):
        return False
    return bool((np.abs(outside - paper).max(1) < 0.05).mean() < 0.5)


def _sharpened(rgb: np.ndarray, corners: np.ndarray, share: float) -> np.ndarray:
    """The four sides once more, in the picture's own pixels. Paper edges are seldom ruler-straight, so the line lies a little inside."""
    height, width = rgb.shape[:2]
    middle = corners.mean(0)
    reach = max(3, round(2.5 * share))
    offsets = np.arange(-reach, reach + 1)
    sides = []
    for one, two in zip(corners, np.roll(corners, -1, 0)):
        way = (two - one) / np.hypot(*(two - one))
        inward = np.array([-way[1], way[0]])
        inward *= np.sign(np.dot(middle - one, inward))
        spots = one + (two - one) * np.linspace(0.06, 0.94, 160)[:, None]
        if (np.abs(spots[:, 0]) < share * 1.6).all() or (np.abs(spots[:, 1]) < share * 1.6).all() or (np.abs(spots[:, 0] - width) < share * 1.6).all() or (np.abs(spots[:, 1] - height) < share * 1.6).all():
            sides.append((one, way))
            continue
        places = spots[:, None] + inward * offsets[None, :, None]
        x, y = places[..., 0].round().astype(int).clip(0, width - 1), places[..., 1].round().astype(int).clip(0, height - 1)
        strip = ndi.gaussian_filter(rgb[y, x], (1.5, 0.35 * share, 0))
        slope = np.linalg.norm(np.gradient(strip, axis=1), axis=2)
        shift = offsets[slope.argmax(1)].astype(float)
        weight = slope.max(1)
        along = np.linspace(-1, 1, len(shift))
        for _ in range(6):
            bend = np.polyfit(along, shift, 1, w=weight)
            weight = slope.max(1) / (1 + ((shift - np.polyval(bend, along)) / max(1.0, 0.3 * share)) ** 2)
        ends = np.polyval(bend, [-1, 1]) + 0.25 * share
        start, stop = spots[0] + inward * ends[0], spots[-1] + inward * ends[1]
        sides.append((start, (stop - start) / np.hypot(*(stop - start))))
    crossed = []
    for (a, along_a), (b, along_b) in zip((sides[3], *sides[:3]), sides):
        run = np.linalg.solve(np.stack([along_a, -along_b], 1), b - a)[0]
        crossed.append(a + along_a * run)
    return np.array(crossed)


def _true_size(corners: np.ndarray, shape: tuple[int, ...]) -> tuple[int, int]:
    """How wide and high the sheet is. The ratio follows from how its sides run together, after Zhang and He, Whiteboard scanning."""
    top, right, bottom, left = np.hypot(*(np.roll(corners, -1, 0) - corners).T)
    wide, high = max(top, bottom), max(left, right)
    centre = np.array([shape[1] / 2, shape[0] / 2])
    a, b, c, d = (np.append(corner - centre, 1.0) for corner in corners)
    k2 = np.dot(np.cross(a, c), d) / np.dot(np.cross(b, c), d)
    k3 = np.dot(np.cross(a, c), b) / np.dot(np.cross(d, c), b)
    n2, n3 = k2 * b - a, k3 * d - a
    if abs(n2[2]) > 0.03 and abs(n3[2]) > 0.03:
        focus = -(n2[0] * n3[0] + n2[1] * n3[1]) / (n2[2] * n3[2])
        if (0.4 * max(shape[:2])) ** 2 < focus < (6 * max(shape[:2])) ** 2:
            scale = np.array([1 / focus, 1 / focus, 1])
            ratio = float(np.sqrt((n2 * n2 * scale).sum() / (n3 * n3 * scale).sum()))
            if 0.75 < ratio / (wide / high) < 1.33:
                high = np.sqrt(wide * high / ratio)
                wide = high * ratio
    return round(wide), round(high)


def _homography(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    rows = []
    for (x, y), (u, v) in zip(source, target):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    return np.append(np.linalg.solve(np.array(rows), target.ravel()), 1).reshape(3, 3)
