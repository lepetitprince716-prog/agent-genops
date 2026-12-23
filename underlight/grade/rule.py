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
_SURELY = 0.002
"""The edge curves inward beside deep blues: with less light than this left, a colour can be inside at the knee and outside before it."""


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
    light = linear(colours.reshape(-1, 3).T)
    cones, cast = np.cbrt(np.maximum(_times(TO_LMS, light), 0)), _cast(said)
    white = _shown(_moved(np.ones((3, 1), np.float32), said, cast))
    made = _within(_moved(cones, said, cast), _times(TO_LAB, cones), light.max(0), max(1.0, float(white.max())))
    return encoded(made).T.reshape(colours.shape)


def _times(way: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """A matrix product written out: numpy's own calls a library that can hang for good when several threads ask it at once."""
    made = np.empty((len(way), rows.shape[1]), np.float32)
    for to, shares in zip(made, way):
        np.multiply(rows[0], shares[0], out=to)
        for row, share in zip(rows[1:], shares[1:]):
            to += row * share
    return made


def _cast(said: Mapping[str, float]) -> np.ndarray:
    """What each kind of cone is multiplied with, so that white takes the colour of the lamp."""
    lab = np.array([1, *(FULL * (said["warmth"] * w + said["tint"] * m) for w, m in zip(WARM, MAGENTA))], np.float32)
    return _times(_FROM_LAB, lab[:, None])[:, 0]


def _moved(cones: np.ndarray, said: Mapping[str, float], cast: np.ndarray) -> np.ndarray:
    lab = _times(TO_LAB * cast, cones)
    tone, colour = np.maximum(lab[0], 0), lab[1:]
    if said["exposure"]:
        stops = np.float32(2 ** (said["exposure"] / 3))
        if stops > 1:
            room = np.sqrt(np.sqrt(1 + (stops**4 - 1) * (tone * tone) ** 2))
            colour *= stops / (room * room * room)
            tone = stops * tone / room
        else:
            tone, colour = tone * stops, colour * stops
    if said["contrast"] > 0:
        power = np.float32(2 ** (0.85 * said["contrast"]))
        is_dark = tone < GREY
        after = np.where(is_dark, tone / GREY, np.clip(1 - tone, 0, 1 - GREY) / (1 - GREY)) ** power
        after = np.where(is_dark, GREY * after, 1 - (1 - GREY) * after)
        colour = colour * np.sqrt(after / np.maximum(tone, 1e-4))
        tone = after
    elif said["contrast"] < 0:
        share = np.float32(1 + 0.5 * said["contrast"])
        tone, colour = FADED + (tone - FADED) * share, colour * np.sqrt(share)
    if said["saturation"] < 0:
        colour = colour * np.float32(1 + said["saturation"])
    elif said["saturation"] > 0:
        colour = colour * (1 + said["saturation"] / (1 + (colour**2).sum(0) / 0.04))
    if any(said[f"{name}_strength"] for name in numbers.TONES):
        dark, bright = 1 - _smooth(0.2, 0.6, tone), _smooth(0.6, 0.95, tone)
        for name, share in zip(numbers.TONES, (dark, 1 - dark - bright, bright)):
            turn = np.deg2rad(said[f"{name}_hue"])
            colour = colour + share * (FULL * said[f"{name}_strength"] * np.array([[np.cos(turn)], [np.sin(turn)]], np.float32))
    return np.stack([tone, *colour]).astype(np.float32)


def _smooth(low: float, high: float, value: np.ndarray) -> np.ndarray:
    share = np.clip((value - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)


def _shown(lab: np.ndarray) -> np.ndarray:
    cones = _times(_FROM_LAB, lab)
    return _times(_FROM_LMS, cones * cones * cones)


def _within(made: np.ndarray, before: np.ndarray, most_before: np.ndarray, brightest: float) -> np.ndarray:
    """Back to what a screen can show. A colour that goes too far turns paler in its own hue, the softer the more room it had."""
    far = _beyond_the_knee(made)
    if len(far):
        now, was = _filled(made[:, far]), np.full(len(far), _KNEE, np.float32)
        had_gone_far = _beyond_the_knee(before[:, far], _SURELY)
        was[had_gone_far] = _filled(before[:, far[had_gone_far]])
        made[:, far] = _paler(made[:, far], _soft(now, np.maximum(was, _KNEE)) / np.maximum(now, 1e-6))
    seen = np.maximum(_shown(made), 0)
    most = seen.max(0)
    lower = _soft(most / np.sqrt(np.sqrt(1 + (1 - brightest**-4) * (most * most) ** 2)), np.maximum(most_before, 0.9))
    return np.clip(seen * (lower / np.maximum(most, 1e-6)), 0, 1)


def _beyond_the_knee(lab: np.ndarray, room: float = 0) -> np.ndarray:
    return np.flatnonzero(_shown(_paler(lab, 1 / _KNEE)).min(0) < room)


def _paler(lab: np.ndarray, by: np.ndarray | float) -> np.ndarray:
    return np.stack([lab[0], *(lab[1:] * by)]).astype(np.float32)


def _filled(lab: np.ndarray) -> np.ndarray:
    """How much of the way from grey to the edge of what a screen shows this colour has gone; 0 while it is far from there."""
    grey, toward = lab[:1] * _FROM_LAB[:, :1], _times(_FROM_LAB[:, 1:], lab[1:])
    # on the way from grey to a colour each light is a cubic of how far one has gone
    none, one, two, three = (_times(_FROM_LMS, part) for part in (grey**3, 3 * grey**2 * toward, 3 * grey * toward**2, toward**3))
    reached, step = np.zeros(lab.shape[1], np.float32), np.float32(0.5 / _KNEE)
    for _ in range(_HALVINGS):
        middle = reached + step
        light = three * middle
        for part in (two, one):
            light += part
            light *= middle
        light += none
        reached += step * (light.min(0) >= 0)
        step /= 2
    return 1 / np.maximum(reached + 2 * step, 1e-3)


def _soft(value: np.ndarray, knee: np.ndarray) -> np.ndarray:
    """The same up to the knee, and from there on ever slower toward 1."""
    room = np.maximum(1 - knee, 1e-6)
    over = np.maximum(value - knee, 0) / room
    return np.where(value > knee, knee + room * over / (1 + over), value)
