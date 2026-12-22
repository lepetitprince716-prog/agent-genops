from __future__ import annotations

from dataclasses import dataclass

import numpy as np

_TO_LMS = np.array(
    [[0.4122214708, 0.5363325363, 0.0514459929],
     [0.2119034982, 0.6806995451, 0.1073969566],
     [0.0883024619, 0.2817188376, 0.6299787005]], np.float32)
_TO_LAB = np.array(
    [[0.2104542553, 0.7936177850, -0.0040720468],
     [1.9779984951, -2.4285922050, 0.4505937099],
     [0.0259040371, 0.7827717662, -0.8086757660]], np.float32)
_LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)

CELLS = 72


def _linear(srgb: np.ndarray) -> np.ndarray:
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def _oklab(srgb: np.ndarray) -> np.ndarray:
    return np.cbrt(_linear(srgb) @ _TO_LMS.T) @ _TO_LAB.T


def _hex(lightness: float, chroma: float, hue: float) -> str:
    """The nearest in-gamut sRGB colour, found by lowering chroma only."""
    while True:
        lab = np.array([lightness, chroma * np.cos(hue), chroma * np.sin(hue)])
        lms = np.linalg.solve(_TO_LAB.astype(np.float64), lab) ** 3
        rgb = np.linalg.solve(_TO_LMS.astype(np.float64), lms)
        if chroma < 1e-3 or (rgb.min() >= -1e-4 and rgb.max() <= 1.0001):
            rgb = np.clip(rgb, 0, 1)
            srgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)
            return "#" + "".join(f"{round(float(value) * 255):02x}" for value in srgb)
        chroma *= 0.94


def _deepen(hue: float, lightness: float) -> float:
    """Yellow and orange turn brown when only darkened; painters move them towards red instead."""
    red, yellow = np.pi * 32 / 180, np.pi * 112 / 180
    if not red < hue < yellow:
        return hue
    return red + (hue - red) * float(np.clip((lightness - 0.55) / 0.25, 0, 1))


def _cell_means(values: np.ndarray, rows: np.ndarray, columns: np.ndarray) -> np.ndarray:
    sums = np.add.reduceat(np.add.reduceat(values, rows[:-1], axis=0), columns[:-1], axis=1)
    area = np.diff(rows)[:, None] * np.diff(columns)[None]
    return sums / (area if values.ndim == 2 else area[..., None])


def plain_background(picture: np.ndarray) -> np.ndarray | None:
    edge = max(2, min(picture.shape[:2]) // 60)
    border = np.concatenate(
        [part.reshape(-1, 3) for part in (picture[:edge], picture[-edge:], picture[:, :edge], picture[:, -edge:])]
    )
    middle = np.median(border, axis=0)
    even = np.mean(np.abs(border - middle).max(axis=1) < 0.04) > 0.85
    return middle if even else None


@dataclass(frozen=True)
class Palette:
    dark: str
    light: str
    paper: str
    accents: tuple[str, ...]


def read_palette(picture: np.ndarray) -> Palette:
    step = max(1, max(picture.shape[:2]) // 256)
    lab = _oklab(picture[::step, ::step].reshape(-1, 3))
    lightness, chroma = lab[:, 0], np.hypot(lab[:, 1], lab[:, 2])

    def tint(mask: np.ndarray) -> float:
        a, b = lab[mask, 1:].mean(axis=0) if mask.any() else lab[:, 1:].mean(axis=0)
        return float(np.arctan2(b, a))

    dark = _hex(0.21, 0.035, tint(lightness <= np.quantile(lightness, 0.15)))
    light = _hex(0.975, 0.008, tint(lightness >= np.quantile(lightness, 0.85)))

    middle = plain_background(picture)
    if middle is not None and middle.min() > 0.8:
        paper = "#" + "".join(f"{round(float(value) * 255):02x}" for value in middle)
    else:
        paper = _hex(0.955, 0.012, tint(np.ones(len(lab), bool)))

    strong = chroma > 0.07
    accents: tuple[str, ...] = ()
    if strong.mean() > 0.015:
        hue = np.arctan2(lab[strong, 2], lab[strong, 1])
        weight, edges = np.histogram(hue, 24, (-np.pi, np.pi), weights=chroma[strong])
        peak = int(np.argmax(weight + 0.5 * (np.roll(weight, 1) + np.roll(weight, -1))))
        main = float(edges[peak] + edges[1] - edges[0] - np.pi / 24)
        near = np.abs(np.angle(np.exp(1j * (hue - main)))) < 0.3
        depth = float(np.quantile(chroma[strong][near], 0.8)) if near.any() else 0.12
        cold = np.pi * 200 / 180 < tint(np.ones(len(lab), bool)) % (2 * np.pi) < np.pi * 300 / 180
        amber = np.pi * 40 / 180 < main < np.pi * 105 / 180
        if not (cold and amber and np.median(lightness) < 0.6):
            accents = tuple(_hex(level, max(depth, 0.2), _deepen(main, level)) for level in np.arange(0.38, 0.93, 0.03))
    return Palette(dark, light, paper, accents)


def read_grid(canvas: np.ndarray, character: np.ndarray | None) -> dict[str, object]:
    height, width = canvas.shape[:2]
    across = max(8, round(CELLS * width / max(width, height)))
    down = max(8, round(CELLS * height / max(width, height)))
    columns = np.linspace(0, width, across + 1).astype(int)
    rows = np.linspace(0, height, down + 1).astype(int)
    luminance = (_linear(canvas) @ _LUMA).astype(np.float64)
    # Perceived lightness keeps dark detail visible to the roughness measure.
    tone = np.cbrt(luminance)
    mean = _cell_means(tone, rows, columns)
    spread = np.sqrt(np.maximum(_cell_means(tone**2, rows, columns) - mean**2, 0))
    grid: dict[str, object] = {
        "columns": across,
        "rows": down,
        "low": np.maximum(mean - spread, 0) ** 3,
        "high": np.minimum(mean + spread, 1) ** 3,
        "rough": spread,
        "cover": np.zeros_like(mean)
        if character is None
        else _cell_means(character.astype(np.float64), rows, columns),
    }
    return {
        key: np.round(value, 4).ravel().tolist() if isinstance(value, np.ndarray) else value
        for key, value in grid.items()
    }
