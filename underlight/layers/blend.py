from __future__ import annotations

from collections.abc import Callable

import numpy as np

PASS_THROUGH = "pass_through"

PSD_KEYS: dict[str, bytes] = {
    "normal": b"norm",
    "multiply": b"mul ",
    "screen": b"scrn",
    "overlay": b"over",
    "add": b"lddg",
    "darken": b"dark",
    "lighten": b"lite",
    "color_dodge": b"div ",
    "color_burn": b"idiv",
    "linear_burn": b"lbrn",
    "soft_light": b"sLit",
    "hard_light": b"hLit",
    "vivid_light": b"vLit",
    "linear_light": b"lLit",
    "pin_light": b"pLit",
    "hard_mix": b"hMix",
    "difference": b"diff",
    "exclusion": b"smud",
    "subtract": b"fsub",
    "divide": b"fdiv",
    "darker_color": b"dkCl",
    "lighter_color": b"lgCl",
    "hue": b"hue ",
    "saturation": b"sat ",
    "color": b"colr",
    "luminosity": b"lum ",
}

_TINY = 1e-6


def _multiply(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return b * s


def _screen(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return b + s - b * s


def _hard_light(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return np.where(s <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))


def _dodge(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return np.where(b <= _TINY, 0, np.minimum(1, b / np.maximum(1 - s, _TINY)))


def _burn(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return np.where(b >= 1 - _TINY, 1, 1 - np.minimum(1, (1 - b) / np.maximum(s, _TINY)))


def _soft_light(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    lifted = np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(np.maximum(b, 0)))
    dark = b - (1 - 2 * s) * b * (1 - b)
    return np.where(s <= 0.5, dark, b + (2 * s - 1) * (lifted - b))


# At the ends of its range Photoshop lets the upper layer win here, unlike plain dodge and burn.
def _vivid_light(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    burnt = 1 - np.minimum(1, (1 - b) / np.maximum(2 * s, _TINY))
    dodged = np.minimum(1, b / np.maximum(2 - 2 * s, _TINY))
    result = np.where(s <= 0.5, burnt, dodged)
    return np.where(s <= _TINY, 0, np.where(s >= 1 - _TINY, 1, result))


def _pin_light(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return np.where(s <= 0.5, np.minimum(b, 2 * s), np.maximum(b, 2 * s - 1))


def _hard_mix(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    total = b + s
    tie = np.abs(total - 1) <= _TINY
    return np.where(tie, b > 0.5, total > 1).astype(np.float32)


def _divide(b: np.ndarray, s: np.ndarray) -> np.ndarray:
    return np.minimum(1, b / np.maximum(s, _TINY))


def _luma(c: np.ndarray) -> np.ndarray:
    return (0.3 * c[..., 0] + 0.59 * c[..., 1] + 0.11 * c[..., 2])[..., None]


def _spread(c: np.ndarray) -> np.ndarray:
    return c.max(axis=-1, keepdims=True) - c.min(axis=-1, keepdims=True)


def _with_luma(c: np.ndarray, luma: np.ndarray) -> np.ndarray:
    c = c + (luma - _luma(c))
    low, high = c.min(axis=-1, keepdims=True), c.max(axis=-1, keepdims=True)
    c = np.where(low < 0, luma + (c - luma) * luma / np.maximum(luma - low, _TINY), c)
    return np.where(high > 1, luma + (c - luma) * (1 - luma) / np.maximum(high - luma, _TINY), c)


def _with_spread(c: np.ndarray, spread: np.ndarray) -> np.ndarray:
    return (c - c.min(axis=-1, keepdims=True)) * spread / np.maximum(_spread(c), _TINY)


_FORMULAS: dict[str, Callable[[np.ndarray, np.ndarray], np.ndarray]] = {
    "normal": lambda b, s: s,
    "multiply": _multiply,
    "screen": _screen,
    "overlay": lambda b, s: _hard_light(s, b),
    "add": lambda b, s: np.minimum(1, b + s),
    "darken": np.minimum,
    "lighten": np.maximum,
    "color_dodge": _dodge,
    "color_burn": _burn,
    "linear_burn": lambda b, s: np.maximum(0, b + s - 1),
    "soft_light": _soft_light,
    "hard_light": _hard_light,
    "vivid_light": _vivid_light,
    "linear_light": lambda b, s: np.clip(b + 2 * s - 1, 0, 1),
    "pin_light": _pin_light,
    "hard_mix": _hard_mix,
    "difference": lambda b, s: np.abs(b - s),
    "exclusion": lambda b, s: b + s - 2 * b * s,
    "subtract": lambda b, s: np.maximum(0, b - s),
    "divide": _divide,
    "darker_color": lambda b, s: np.where(_luma(s) < _luma(b), s, b),
    "lighter_color": lambda b, s: np.where(_luma(s) > _luma(b), s, b),
    "hue": lambda b, s: _with_luma(_with_spread(s, _spread(b)), _luma(b)),
    "saturation": lambda b, s: _with_luma(_with_spread(b, _spread(s)), _luma(b)),
    "color": lambda b, s: _with_luma(s, _luma(b)),
    "luminosity": lambda b, s: _with_luma(b, _luma(s)),
}


def blend(mode: str, backdrop: np.ndarray, source: np.ndarray) -> np.ndarray:
    return _FORMULAS[mode](backdrop, source)
