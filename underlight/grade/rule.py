"""One colour in, one colour out. `desk/page/grade/rule.js` says the same for the graphics card; a test holds the two together.

Everything happens in Oklab, where equal steps look equal, on floating point numbers. A rule that never looks at a neighbour can be
handed on as a `.cube`.
"""
from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from ..flats.colour import TO_LAB, TO_LMS
from . import numbers

_FROM_LMS, _FROM_LAB = (np.linalg.inv(way.astype(np.float64)).astype(np.float32) for way in (TO_LMS, TO_LAB))
FULL = 0.1
"""How far a colour moves at full strength: warmth, tint and the three tones share one measure, so blue lights undo a warm white."""
WARM, MAGENTA = (0.2, 0.98), (0.95, -0.312)
GREY, FADED = 0.55, 0.75
_KNEE = 0.8
_HALVINGS = 12


def linear(encoded: np.ndarray) -> np.ndarray:
    return np.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4).astype(np.float32)


def encoded(light: np.ndarray) -> np.ndarray:
    return np.where(light <= 0.0031308, light * 12.92, 1.055 * np.maximum(light, 1e-9) ** (1 / 2.4) - 0.055).astype(np.float32)


def graded(colours: np.ndarray, given: Mapping[str, float]) -> np.ndarray:
    """Red, green and blue from 0 to 1 in the last axis, as a file holds them, and so they come back."""
    said = numbers.read(given)
    colours = np.asarray(colours, np.float32)
    if numbers.rests(said):
        return colours
    light = linear(colours).reshape(-1, 3)
    cones, cast = np.cbrt(np.maximum(light @ TO_LMS.T, 0)), _cast(said)
    white = _shown(_moved(np.ones((1, 3), np.float32), said, cast))
    made = _within(_moved(cones, said, cast), cones @ TO_LAB.T, _most(light), max(1.0, float(white.max())))
    return encoded(made).reshape(colours.shape)


def _cast(said: Mapping[str, float]) -> np.ndarray:
    """What each kind of cone is multiplied with, so that white takes the colour of the lamp."""
    lab = np.array([1, *(FULL * (said["warmth"] * w + said["tint"] * m) for w, m in zip(WARM, MAGENTA))], np.float32)
    return _FROM_LAB @ lab


def _moved(cones: np.ndarray, said: Mapping[str, float], cast: np.ndarray) -> np.ndarray:
    lab = (cones * cast) @ TO_LAB.T
    tone, colour = np.maximum(lab[:, :1], 0), lab[:, 1:]
    if said["exposure"]:
        stops = np.float32(2 ** (said["exposure"] / 3))
        if stops > 1:
            room = 1 + (stops**4 - 1) * tone**4
            colour = colour * stops * room**-0.75
            tone = stops * tone / room**0.25
        else:
            tone, colour = tone * stops, colour * stops
    if said["contrast"] > 0:
        power = np.float32(2 ** (0.85 * said["contrast"]))
        dark = GREY * (np.minimum(tone, GREY) / GREY) ** power
        bright = (1 - GREY) * (np.clip(1 - tone, 0, 1 - GREY) / (1 - GREY)) ** power
        after = np.where(tone < GREY, dark, 1 - bright)
        colour = colour * np.sqrt(after / np.maximum(tone, 1e-4))
        tone = after
    elif said["contrast"] < 0:
        share = np.float32(1 + 0.5 * said["contrast"])
        tone, colour = FADED + (tone - FADED) * share, colour * np.sqrt(share)
    if said["saturation"] < 0:
        colour = colour * np.float32(1 + said["saturation"])
    elif said["saturation"] > 0:
        colour = colour * (1 + said["saturation"] / (1 + (colour**2).sum(1, keepdims=True) / 0.04))
    if any(said[f"{name}_strength"] for name in numbers.TONES):
        dark, bright = 1 - _smooth(0.2, 0.6, tone), _smooth(0.6, 0.95, tone)
        for name, share in zip(numbers.TONES, (dark, 1 - dark - bright, bright)):
            turn = np.deg2rad(said[f"{name}_hue"])
            colour = colour + share * (FULL * said[f"{name}_strength"] * np.array([np.cos(turn), np.sin(turn)], np.float32))
    return np.concatenate([tone, colour], 1).astype(np.float32)


def _smooth(low: float, high: float, value: np.ndarray) -> np.ndarray:
    share = np.clip((value - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)


def _shown(lab: np.ndarray) -> np.ndarray:
    return (lab @ _FROM_LAB.T) ** 3 @ _FROM_LMS.T


def _within(made: np.ndarray, before: np.ndarray, most_before: np.ndarray, brightest: float) -> np.ndarray:
    """Back to what a screen can show. A colour that goes too far turns paler in its own hue, the softer the more room it had."""
    far = np.flatnonzero(_least(_shown(_paler(made, 1 / _KNEE))) < 0)
    if len(far):
        now, was = _filled(made[far]), _filled(before[far])
        made = made.copy()
        made[far] = _paler(made[far], _soft(now, np.maximum(was, _KNEE)) / np.maximum(now, 1e-6))
    seen = np.maximum(_shown(made), 0)
    most = _most(seen)
    lower = _soft(most / (1 + (1 - brightest**-4) * most**4) ** 0.25, np.maximum(most_before, 0.9))
    return np.clip(seen * (lower / np.maximum(most, 1e-6)), 0, 1)


def _least(colours: np.ndarray) -> np.ndarray:
    return np.minimum(np.minimum(colours[:, 0], colours[:, 1]), colours[:, 2])


def _most(colours: np.ndarray) -> np.ndarray:
    return np.maximum(np.maximum(colours[:, 0], colours[:, 1]), colours[:, 2])[:, None]


def _paler(lab: np.ndarray, by: np.ndarray | float) -> np.ndarray:
    return np.concatenate([lab[:, :1], lab[:, 1:] * by], 1).astype(np.float32)


def _filled(lab: np.ndarray) -> np.ndarray:
    """How much of the way from grey to the edge of what a screen shows this colour has gone; 0 while it is far from there."""
    grey, toward = lab[:, :1] @ _FROM_LAB.T[:1], lab[:, 1:] @ _FROM_LAB.T[1:]
    # on the way from grey to a colour each light is a cubic of how far one has gone
    light = [((grey**3) @ row, (3 * grey**2 * toward) @ row, (3 * grey * toward**2) @ row, (toward**3) @ row) for row in _FROM_LMS]
    low, high = np.zeros(len(lab), np.float32), np.full(len(lab), 1 / _KNEE, np.float32)
    for _ in range(_HALVINGS):
        middle = (low + high) / 2
        fits = np.logical_and.reduce([((d * middle + c) * middle + b) * middle + a >= 0 for a, b, c, d in light])
        low, high = np.where(fits, middle, low), np.where(fits, high, middle)
    return 1 / np.maximum(high, 1e-3)[:, None]


def _soft(value: np.ndarray, knee: np.ndarray) -> np.ndarray:
    """The same up to the knee, and from there on ever slower toward 1."""
    room = np.maximum(1 - knee, 1e-6)
    over = np.maximum(value - knee, 0) / room
    return np.where(value > knee, knee + room * over / (1 + over), value)
