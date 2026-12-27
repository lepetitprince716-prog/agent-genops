from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

Box = tuple[float, float, float, float]

_TO_LMS = np.array(
    [[0.4122214708, 0.5363325363, 0.0514459929],
     [0.2119034982, 0.6806995451, 0.1073969566],
     [0.0883024619, 0.2817188376, 0.6299787005]], np.float32)
_TO_LAB = np.array(
    [[0.2104542553, 0.7936177850, -0.0040720468],
     [1.9779984951, -2.4285922050, 0.4505937099],
     [0.0259040371, 0.7827717662, -0.8086757660]], np.float32)
_LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)

CELLS = 84
_SEEN = 2048


def read_scene(picture: np.ndarray, keep_clear: Sequence[Box] = (), figure: np.ndarray | None = None) -> dict[str, Any]:
    """Everything the lettering is chosen by. Lengths are in thousandths of the picture's width.

    `figure` says for every cell how much it belongs to what the picture is about. `clear` are boxes an AI or a person
    named, as shares of the picture; nothing is ever set on them. A part of a picture is given its share of the whole picture's
    `figure`, because a cut figure no longer stands out. `cutout` is there when letters can stand behind the figure.
    An enlarged picture is looked at in the size it had before, which takes a fifth of the time.
    """
    height, width = picture.shape[:2]
    tall = 1000 * height / width
    if figure is None and max(height, width) > _SEEN:
        picture = _reduced(picture, _SEEN)
        height, width = picture.shape[:2]
    left, top, right, bottom = _frame(picture)
    grid = _grid(picture)
    inside = picture[top:bottom, left:right]
    rows, columns = (np.linspace(0, side, count + 1).astype(int) for side, count in ((height, grid["rows"]), (width, grid["columns"])))
    figure = _cell_means(_figure(inside, picture.shape[:2], (left, top)) if figure is None else figure, rows, columns)
    share = 1000 / width
    cut = flat_figure(picture)
    return {
        "tall": round(tall, 2),
        "frame": [round(float(side) * share, 1) for side in (left, top, right, bottom)],
        "clear": [[round(float(x), 1) for x in (a * 1000, b * tall, c * 1000, d * tall)] for a, b, c, d in keep_clear],
        "inks": _inks(picture),
        "mood": _mood(picture),
        "grid": {**{key: value if isinstance(value, int) else _flat(value) for key, value in grid.items()}, "figure": _flat(figure), "cutout": None if cut is None else _flat(_cell_means(cut, rows, columns))},
    }


def flat_figure(picture: np.ndarray) -> np.ndarray | None:
    """The figure cut out of an even ground, as coverage from 0 to 1, or nothing when the ground is not even enough to be sure."""
    height, width = picture.shape[:2]
    edge = max(2, min(height, width) // 60)
    border = np.concatenate([part.reshape(-1, 3) for part in (picture[:edge], picture[-edge:], picture[:, :edge], picture[:, -edge:])])
    ground = np.median(border, axis=0)
    if np.mean(np.abs(border - ground).max(axis=1) < 0.05) < 0.8:
        return None
    lab, middle = _oklab(picture), _oklab(ground[None])[0]
    away = np.sqrt((((lab - middle) * np.array([1, 2, 2], np.float32)) ** 2).sum(axis=-1))
    cover = np.clip((away - 0.05) / 0.07, 0, 1).astype(np.float32)
    whole = np.maximum(cover, _closed(cover))
    # A drawing whose ground shows through its lines has no outline to stand letters behind.
    return whole if 0.03 < whole.mean() < 0.5 and cover.sum() > 0.93 * whole.sum() else None


def _closed(cover: np.ndarray) -> np.ndarray:
    """Where the ground cannot be reached from outside without crossing the figure."""
    height, width = cover.shape
    scale = min(1, 512 / max(height, width))
    small = Image.fromarray(np.rint(cover * 255).astype(np.uint8)).resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.BOX)
    inside = ~_reached(np.asarray(small) <= 90) & (np.asarray(small) <= 90)
    return np.asarray(Image.fromarray(inside.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(3)).resize((width, height), Image.Resampling.BILINEAR), np.float32) / 255


def _reached(ground: np.ndarray) -> np.ndarray:
    """The ground that hangs together with the border, spread along whole runs at a time."""
    def spread(reached: np.ndarray, ground: np.ndarray) -> np.ndarray:
        begins = np.ones(ground.shape, bool)
        begins[:, 1:] = ground[:, 1:] != ground[:, :-1]
        run = np.cumsum(begins.ravel()) - 1
        return (np.bincount(run, reached.ravel()) > 0)[run].reshape(ground.shape) & ground

    reached = ground.copy()
    reached[1:-1, 1:-1] = False
    while True:
        further = spread(spread(reached, ground).T, ground.T).T
        if (further == reached).all():
            return reached
        reached = further


def _linear(srgb: np.ndarray) -> np.ndarray:
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def _oklab(srgb: np.ndarray) -> np.ndarray:
    return np.cbrt(_linear(srgb) @ _TO_LMS.T) @ _TO_LAB.T


def _hex(lightness: float, a: float, b: float) -> str:
    """The nearest in-gamut sRGB colour, found by lowering chroma only."""
    while True:
        lms = np.linalg.solve(_TO_LAB.astype(np.float64), np.array([lightness, a, b])) ** 3
        rgb = np.linalg.solve(_TO_LMS.astype(np.float64), lms)
        if np.hypot(a, b) < 1e-3 or (rgb.min() >= -1e-4 and rgb.max() <= 1.0001):
            rgb = np.clip(rgb, 0, 1)
            srgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)
            return "#" + "".join(f"{round(float(value) * 255):02x}" for value in srgb)
        a, b = a * 0.94, b * 0.94


def _cell_means(values: np.ndarray, rows: np.ndarray, columns: np.ndarray) -> np.ndarray:
    sums = np.add.reduceat(np.add.reduceat(values.astype(np.float64), rows[:-1], axis=0), columns[:-1], axis=1)
    return sums / (np.diff(rows)[:, None] * np.diff(columns)[None])


def _flat(values: np.ndarray) -> list[float]:
    return np.round(values, 3).ravel().tolist()


def _reduced(picture: np.ndarray, side: int, calm: int = 0) -> np.ndarray:
    height, width = picture.shape[:2]
    scale = side / max(height, width)
    size = max(8, round(width * scale)), max(8, round(height * scale))
    image = Image.fromarray(np.rint(picture * 255).astype(np.uint8))
    if calm:
        image = image.resize((size[0] * 2, size[1] * 2), Image.Resampling.BOX).filter(ImageFilter.MedianFilter(calm))
    return np.asarray(image.resize(size, Image.Resampling.BOX), np.float32) / 255


def _frame(picture: np.ndarray) -> tuple[int, int, int, int]:
    """A print often has bare paper around it. Letters belong to the printed part."""
    small = _oklab(_reduced(picture, 160))
    height, width = small.shape[:2]
    paper = np.median(np.concatenate([small[0], small[-1], small[:, 0], small[:, -1]]), axis=0)
    same = np.sqrt(((small - paper) ** 2).sum(axis=-1)) < 0.07
    found = []
    for lines, length in ((same.T, width), (same, height), (same.T[::-1], width), (same[::-1], height)):
        even = [float(line.mean()) for line in lines[: length // 5]]
        depth = next((n for n, share in enumerate(even) if share < 0.45), 0)
        found.append(depth / length if depth and min(even[:depth]) > 0.55 else 0.0)
    if sum(depth > 0 for depth in found) < 3:
        found = [0.0] * 4
    full_height, full_width = picture.shape[:2]
    left, top, right, bottom = found
    return round(left * full_width), round(top * full_height), round((1 - right) * full_width), round((1 - bottom) * full_height)


def _figure(picture: np.ndarray, shape: tuple[int, int], at: tuple[int, int]) -> np.ndarray:
    """What stands out: hard to reach from the edge without crossing another colour, and of a colour that is rare here."""
    lab = _oklab(_reduced(picture, 110, calm=5)) * np.array([1, 1.6, 1.6], np.float32)
    found = np.sqrt(_spread(_behind_a_barrier(lab)) * _spread(_rare(lab)))
    image = Image.fromarray(np.rint(np.clip(found * 1.5, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    whole = np.zeros(shape, np.float32)
    height, width = picture.shape[:2]
    whole[at[1]:at[1] + height, at[0]:at[0] + width] = np.asarray(image.resize((width, height), Image.Resampling.BILINEAR), np.float32) / 255
    return whole


def _spread(values: np.ndarray) -> np.ndarray:
    low = values.min()
    return np.clip((values - low) / (np.quantile(values, 0.995) - low + 1e-6), 0, 1)


def _behind_a_barrier(lab: np.ndarray) -> np.ndarray:
    """Minimum barrier distance from the edge, three sweeps over a small picture."""
    height, width, channels = lab.shape
    total = np.zeros((height, width), np.float32)
    for channel in range(channels):
        value = lab[..., channel].tolist()
        high, low = [row[:] for row in value], [row[:] for row in value]
        away = [[0.0 if y in (0, height - 1) or x in (0, width - 1) else 9.0 for x in range(width)] for y in range(height)]
        for sweep in range(3):
            step = -1 if sweep % 2 else 1
            for y in range(1, height - 1)[::step]:
                for x in range(1, width - 1)[::step]:
                    here = value[y][x]
                    for v, w in ((y - step, x), (y, x - step)):
                        up, down = max(high[v][w], here), min(low[v][w], here)
                        if up - down < away[y][x]:
                            away[y][x], high[y][x], low[y][x] = up - down, up, down
        total += np.array(away, np.float32)
    return total


def _rare(lab: np.ndarray) -> np.ndarray:
    flat = lab.reshape(-1, 3)
    steps = np.minimum((flat - flat.min(axis=0)) / (np.ptp(flat, axis=0) + 1e-6), 0.999) * np.array([10, 8, 8])
    key = steps.astype(int) @ np.array([64, 8, 1])
    _, where, count = np.unique(key, return_inverse=True, return_counts=True)
    where = where.ravel()
    centre = np.stack([np.bincount(where, flat[:, c]) / count for c in range(3)], axis=1)
    apart = np.sqrt(((centre[:, None] - centre[None]) ** 2).sum(axis=-1)) @ count / count.sum()
    return apart[where].reshape(lab.shape[:2])


def _inks(picture: np.ndarray) -> dict[str, Any]:
    """Colours to letter with, taken from the picture: its own strong ones, its dark, its light, and a paper to go beside it.
    `tones` are quiet colours that cover much of it, such as wet grass or a pale sky. They are papers, never letters.
    `glow` is a small warm light in a cool picture, such as a lit window at night. It is too small for the others and the first thing one sees."""
    flat = _oklab(_reduced(picture, 128, calm=3).reshape(-1, 3))
    lightness, chroma = flat[:, 0], np.hypot(flat[:, 1], flat[:, 2])

    def tint(mask: np.ndarray, strength: float) -> tuple[float, float]:
        a, b = flat[mask, 1:].mean(axis=0)
        return tuple(strength * np.array([a, b]) / max(float(np.hypot(a, b)), 1e-6))

    dark = _hex(0.2, *tint(lightness <= np.quantile(lightness, 0.2), 0.03))
    light = _hex(0.97, *tint(lightness >= np.quantile(lightness, 0.8), 0.012))
    paper = _hex(0.945, *tint(chroma >= np.quantile(chroma, 0.5), 0.018))
    own, tones = [], []
    for centre, share in _clusters(flat):
        depth = float(np.hypot(centre[1], centre[2]))
        if depth > 0.055:
            own.append({"ink": _hex(*map(float, centre)), "share": round(share, 4), "strength": round(depth, 3)})
        elif depth > 0.035 and share > 0.08 or 0.7 < centre[0] < 0.9 and share > 0.12:
            tones.append({"ink": _hex(*map(float, centre)), "share": round(share, 4), "strength": round(depth, 3)})
    own.sort(key=lambda one: -one["strength"] * min(one["share"], 0.04) ** 0.25)
    return {"dark": dark, "light": light, "paper": paper, "own": own[:6], "tones": sorted(tones, key=lambda one: -one["share"])[:3], "glow": _glow(flat, own)}


def _glow(flat: np.ndarray, own: list[dict[str, Any]]) -> dict[str, Any] | None:
    lightness, a, b = flat.T
    chroma, hue, whole = np.hypot(a, b), np.degrees(np.arctan2(b, a)), flat.mean(axis=0)
    lit = (lightness > whole[0] + 0.22) & (chroma > 0.09) & (hue > 40) & (hue < 115)
    share = float(lit.mean())
    if not 0.003 < share < 0.02 or whole[2] > -0.02:
        return None
    strength = 0.145
    way = strength * flat[lit, 1:].mean(axis=0) / np.hypot(*flat[lit, 1:].mean(axis=0))
    return {"ink": _hex(0.87, *map(float, way)), "share": round(share, 4), "strength": strength}


def _clusters(flat: np.ndarray, count: int = 9) -> list[tuple[np.ndarray, float]]:
    """k-means that starts from colours far apart, so that a small red cap in blue water has a cluster of its own."""
    space = flat * np.array([0.7, 1.8, 1.8], np.float32)
    seeds = [int(np.argmax(np.bincount(np.argmin(((space[:, None] - space[None, ::97]) ** 2).sum(-1), axis=1))))]
    middle = space[::97][seeds]
    while len(middle) < count:
        away = ((space[:, None] - middle[None]) ** 2).sum(-1).min(axis=1)
        middle = np.concatenate([middle, space[[int(np.argsort(away)[-max(1, len(away) // 250)])]]])
    for _ in range(8):
        near = ((space[:, None] - middle[None]) ** 2).sum(-1).argmin(axis=1)
        middle = np.stack([space[near == n].mean(axis=0) if (near == n).any() else middle[n] for n in range(count)])
    return [(flat[near == n].mean(axis=0), float((near == n).mean())) for n in range(count) if (near == n).mean() > 0.002]


def _mood(picture: np.ndarray) -> dict[str, float]:
    """Numbers from 0 to 1 that a typeface can be matched to."""
    small = _reduced(picture, 512)
    lab = _oklab(small)
    tone = lab[..., 0]
    step = np.hypot(np.diff(tone, axis=0)[:, :-1], np.diff(tone, axis=1)[:-1])
    flat, hard = float((step < 0.006).mean()), float((step > 0.12).mean())
    return {name: round(float(np.clip(value, 0, 1)), 3) for name, value in {
        "graphic": hard / 0.08 * 0.6 + flat * 0.5, "dark": 1.35 - 1.5 * float(tone.mean()),
        "colour": float(np.hypot(lab[..., 1], lab[..., 2]).mean()) / 0.13, "busy": float((step > 0.03).mean()) / 0.4,
    }.items()}


def _grid(picture: np.ndarray) -> dict[str, Any]:
    height, width = picture.shape[:2]
    across, down = (max(8, round(CELLS * side / max(width, height))) for side in (width, height))
    columns, rows = np.linspace(0, width, across + 1).astype(int), np.linspace(0, height, down + 1).astype(int)
    # Perceived lightness keeps dark detail visible to the roughness measure.
    tone = np.cbrt(_linear(picture) @ _LUMA)
    mean = _cell_means(tone, rows, columns)
    spread = np.sqrt(np.maximum(_cell_means(tone**2, rows, columns) - mean**2, 0))
    return {"columns": across, "rows": down, "low": np.maximum(mean - spread, 0) ** 3, "high": np.minimum(mean + spread, 1) ** 3, "rough": spread}
