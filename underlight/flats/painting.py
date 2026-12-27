import numpy as np
from scipy import ndimage

from .aligning import moved, offset
from .checks import coverage, label_map, picture, scale
from .colour import oklab

_LEVELS = 96
_PER_REGION = 6000


def paint(
    labels: np.ndarray,
    guide: np.ndarray,
    palette: np.ndarray | None = None,
    merge: float = 0.02,
    lines: np.ndarray | None = None,
    shaded: bool = True,
) -> np.ndarray:
    """Give every region one colour from the guide.

    ``merge`` is the OKLab distance within which regions share one colour; 0 keeps them apart.
    ``palette`` (Nx3, sRGB 0..1) restricts the result to exactly those colours.
    ``lines`` lets the sampling skip ink inside a region as well as along its border.
    ``shaded`` says that a dark region may be a lighter neighbour in shadow; false where the guide was asked for flat colours.
    A guide that sits a few pixels off the drawing is read at its true place.
    """
    labels = label_map(labels)
    guide = picture(guide, "guide", labels.shape)
    if lines is not None:
        lines = coverage(lines, "lines", labels.shape)
    if merge < 0:
        raise ValueError("merge must not be negative")
    if palette is not None:
        palette = np.asarray(palette, np.float32)
        if palette.ndim != 2 or palette.shape[1] != 3 or not len(palette):
            raise ValueError("palette must be Nx3 with at least one colour")
        if not ((palette >= 0) & (palette <= 1)).all():
            raise ValueError("palette values must lie in 0..1")

    _, dense = np.unique(labels, return_inverse=True)
    dense = dense.reshape(labels.shape)
    area = np.bincount(dense.ravel())
    edge = _borders(dense)
    marks = edge if lines is None else lines > 0.5
    dy, dx = offset(marks, guide)
    region, rgb, room = _samples(dense, moved(guide, -dy, -dx), edge, lines)
    colour, dark = _tones(region, rgb, len(area))
    if merge > 0:
        around = _touching(dense)
        if shaded:
            colour = _lift(colour, dark, area, around, merge)
        colour = _unify(colour, area, room, around, merge)
    if palette is not None:
        colour = palette[_nearest(oklab(colour), oklab(palette))]
    return colour[dense]


def _borders(dense: np.ndarray) -> np.ndarray:
    edge = np.zeros(dense.shape, bool)
    across, down = dense[:, 1:] != dense[:, :-1], dense[1:] != dense[:-1]
    edge[:, 1:] |= across
    edge[:, :-1] |= across
    edge[1:] |= down
    edge[:-1] |= down
    return edge


def _touching(dense: np.ndarray) -> list[list[int]]:
    count = int(dense.max()) + 1
    keys = []
    for a, b in ((dense[1:], dense[:-1]), (dense[:, 1:], dense[:, :-1])):
        apart = a != b
        a, b = a[apart].astype(np.int64), b[apart].astype(np.int64)
        keys += [a * count + b, b * count + a]
    around: list[list[int]] = [[] for _ in range(count)]
    for key in np.unique(np.concatenate(keys)).tolist():
        around[key // count].append(key % count)
    return around


def _samples(
    dense: np.ndarray, guide: np.ndarray, edge: np.ndarray, lines: np.ndarray | None
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Clean guide pixels sorted by region, and how far each region reaches from its edges."""
    count = int(dense.max()) + 1
    blocked = edge if lines is None else edge | (lines > 0.3)
    if blocked.any():
        depth = ndimage.distance_transform_edt(~blocked).ravel()
    else:
        depth = np.full(dense.size, max(dense.shape), float)
    ids = dense.ravel()
    deepest = np.zeros(count)
    np.maximum.at(deepest, ids, depth)
    need = np.minimum(6.0 * scale(dense.shape) + 1.0, 0.6 * deepest)
    chosen = np.flatnonzero(depth >= need[ids])
    region = ids[chosen]
    rate = np.minimum(1.0, _PER_REGION / np.bincount(region, minlength=count))
    # Golden-ratio thinning spreads the samples evenly and repeats exactly from run to run.
    order = np.argsort(region, kind="stable")
    ticks = np.arange(chosen.size) * 0.6180339887498949 % 1.0
    order = order[ticks < rate[region[order]] + 1e-9]
    first = np.setdiff1d(np.arange(count), region[order])
    if first.size:
        fallback = np.searchsorted(np.sort(region), first)
        order = np.concatenate([order, np.argsort(region, kind="stable")[fallback]])
        order = order[np.argsort(region[order], kind="stable")]
    return region[order], guide.reshape(-1, 3)[chosen[order]], deepest / scale(dense.shape)


def _median(values: np.ndarray, region: np.ndarray, count: int) -> np.ndarray:
    size = np.bincount(region, minlength=count)
    start = np.cumsum(size) - size
    middle = (start + size // 2).clip(0, len(values) - 1)
    return np.stack(
        [channel[np.lexsort((channel, region))][middle] for channel in values.T], 1
    )


def _tones(region: np.ndarray, rgb: np.ndarray, count: int) -> tuple[np.ndarray, np.ndarray]:
    """The lit colour of each region and its main shadow colour, NaN where there is none.

    Lit means the lightest well-populated tone of the leading hue, so small highlights lose.
    """
    lab = oklab(rgb)
    level = np.clip((lab[:, 0] * _LEVELS).astype(int), 0, _LEVELS - 1)
    key = region * _LEVELS + level
    cells = count * _LEVELS
    mass = np.bincount(key, minlength=cells).reshape(count, _LEVELS).astype(float)
    tint = np.stack(
        [np.bincount(key, lab[:, c], cells).reshape(count, _LEVELS) for c in (1, 2)], 2
    )
    kernel = np.array([1.0, 2.0, 3.0, 2.0, 1.0])
    mass = ndimage.convolve1d(mass, kernel, 1, mode="constant")
    tint = ndimage.convolve1d(tint, kernel, 1, mode="constant") / np.maximum(mass, 1e-9)[..., None]

    rows = np.arange(count)
    lead = mass.argmax(1)
    padded = np.pad(mass, ((0, 0), (1, 1)))
    peak = (mass >= padded[:, :-2]) & (mass > padded[:, 2:])
    kin = np.linalg.norm(tint - tint[rows, lead][:, None], axis=2) < 0.07
    strong = mass >= 0.2 * mass[rows, lead][:, None]
    tones = peak & kin & strong
    levels = np.arange(_LEVELS)
    lit = np.where(tones & (levels >= lead[:, None]), levels, -1).max(1)
    lit = np.where(lit < 0, lead, lit)
    darker = np.where(tones & (levels <= lit[:, None] - 5), mass, 0)
    dark = darker.argmax(1)

    def around(chosen: np.ndarray) -> np.ndarray:
        close = np.abs(level - chosen[region]) <= 2
        close &= np.linalg.norm(lab[:, 1:] - tint[rows, chosen][region], axis=1) < 0.05
        missing = np.bincount(region[close], minlength=count) == 0
        close |= missing[region]
        return _median(rgb[close], region[close], count)

    shaded = around(dark)
    shaded[darker.max(1) == 0] = np.nan
    return around(lit), shaded


def _lift(
    colour: np.ndarray, shaded: np.ndarray, area: np.ndarray, around: list[list[int]], reach: float
) -> np.ndarray:
    """Give regions lying wholly in shadow the lit colour of the same material next to them.

    What a shadow does to a colour is learnt from regions that show both tones.
    """
    ratio = shaded / np.maximum(colour, 1e-3)
    real = ((ratio > 0.3) & (ratio < 1.0)).all(1) & (ratio.mean(1) < 0.86)
    proof = np.flatnonzero(real & (colour.min(1) > 0.08))
    tints: list[np.ndarray] = []
    left = proof[np.argsort(-area[proof], kind="stable")]
    while left.size and len(tints) < 6:
        group = np.abs(ratio[left] - ratio[left[0]]).max(1) < 0.06
        if area[left[group]].sum() > 0.002 * area.sum():
            tints.append(np.average(ratio[left[group]], axis=0, weights=area[left[group]]))
        left = left[~group]
    if not tints:
        return colour
    lifted = colour.copy()
    lab = oklab(colour)
    for node in np.argsort(-lab[:, 0], kind="stable"):
        near = [other for other in around[node] if lab[other, 0] > lab[node, 0] + 0.05]
        if not near:
            continue
        darkened = oklab(lifted[near][:, None] * np.array(tints, np.float32))
        away = np.linalg.norm(darkened - lab[node], axis=2).min(1)
        if away.min() < 1.2 * reach:
            lifted[node] = lifted[near[int(away.argmin())]]
    return lifted


def _unify(
    colour: np.ndarray, area: np.ndarray, room: np.ndarray, around: list[list[int]], reach: float
) -> np.ndarray:
    # Lightness varies more within one material than hue does.
    place = oklab(colour) * np.array([0.6, 1.0, 1.0], np.float32)
    owner = np.full(len(colour), -1)
    solid = room >= 5.0
    for group in (solid, ~solid):
        for lead in np.flatnonzero(group)[np.argsort(-area[group], kind="stable")]:
            if owner[lead] >= 0:
                continue
            if not solid[lead]:
                # Slivers show mixed colour, so a neighbour's colour is trusted from further off.
                settled = np.unique([owner[other] for other in around[lead] if owner[other] >= 0])
                if settled.size:
                    away = np.linalg.norm(place[settled] - place[lead], axis=1)
                    slack = 1 - room[lead] / 5.0
                    if away.min() >= reach * (1 + 2 * slack) and slack > 0.2:
                        away = _through_ink(colour[lead], colour[settled])
                    if away.min() < reach * (1 + 2 * slack):
                        owner[lead] = settled[away.argmin()]
                        continue
            near = (owner < 0) & (np.linalg.norm(place - place[lead], axis=1) < reach)
            near[lead] = True
            owner[near] = lead
    return colour[owner]


def _through_ink(colour: np.ndarray, choices: np.ndarray) -> np.ndarray:
    """OKLab distance once up to 45 percent dark ink is mixed into each choice."""
    share = np.linspace(0, 0.45, 10)[:, None, None]
    mixed = choices * (1 - share) + 0.1 * share
    return np.linalg.norm(oklab(mixed) - oklab(colour), axis=2).min(0)


def _nearest(points: np.ndarray, choices: np.ndarray) -> np.ndarray:
    return ((points[:, None] - choices) ** 2).sum(2).argmin(1)
