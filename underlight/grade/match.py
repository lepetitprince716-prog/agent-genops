"""Finds the numbers that bring a picture somewhere: to an even light, or to the colours of another picture. The rule itself is tried until it fits."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..flats.colour import oklab
from . import numbers, rule

_SEEN = 3000
_AT = (0.04, 0.25, 0.5, 0.75, 0.96)
_ENDS = (0.005, 0.25, 0.5, 0.75, 0.995)
"""A single lamp in the dark is already as bright as that picture gets."""
_LIGHT, _HUE, _FULL = 3.0, 12.0, 5.0
_EFFORT = {"exposure": 0.05, "contrast": 0.08, "warmth": 0.06, "tint": 0.08, "saturation": 0.08}
_TONE_EFFORT = 0.2
_TIDY = {"exposure": (-0.02, 0.5), "contrast": (-0.02, 0.3), "warmth": (-0.1, 0.1), "tint": (-0.04, 0.04), "saturation": (-0.02, 0.12)}
_LIVELIER = 0.08
_LIKE = {"exposure": 0.7, "contrast": 0.6, "warmth": 0.7, "tint": 0.4, "saturation": 0.6, **{f"{tone}_strength": 0.6 for tone in numbers.TONES}, "highlights_strength": 0.35}
_FAR = 0.06
"""A cast that goes further than this paints over the picture instead of lending it a colour."""


@dataclass(frozen=True)
class Nature:
    """How light lies on a picture: its tones from dark to bright, the mean colour of its dark, middle and bright third, and how far its colours lie apart."""

    tones: np.ndarray
    casts: np.ndarray
    full: float


def seen(picture: np.ndarray) -> np.ndarray:
    """A few thousand colours, spread evenly over it."""
    flat = picture.reshape(-1, 3)
    return flat[np.linspace(0, len(flat) - 1, min(_SEEN, len(flat))).astype(np.int64)]


def nature(colours: np.ndarray, at: tuple[float, ...] = _AT) -> Nature:
    lab = oklab(colours)
    lab = lab[np.argsort(lab[:, 0], kind="stable")]
    count = len(lab)
    thirds = [lab[round(count * part / 3) : max(round(count * (part + 1) / 3), 1)] for part in range(3)]
    casts = [third[:, 1:].mean(0) for third in thirds]
    return Nature(np.quantile(lab[:, 0], at), np.array(casts), float(np.sqrt(np.mean([((third[:, 1:] - cast) ** 2).sum(1).mean() for third, cast in zip(thirds, casts)]))))


def tidied(picture: np.ndarray) -> dict[str, float]:
    """An even light: black that is dark, white that is bright, and a little of a colour cast taken away. Night stays night, and cream paper stays cream."""
    colours = seen(picture)
    its = nature(colours, _ENDS)
    dark, _, middle, _, bright = its.tones
    if bright - dark < 0.06:
        return dict(numbers.REST)
    goal_dark, goal_bright = dark - min(0.12, 0.6 * max(dark - 0.16, 0)), max(bright, bright + 0.7 * (0.97 - bright))
    goal_middle = goal_dark + (goal_bright - goal_dark) * (middle - dark) / (bright - dark)
    goal_middle += 0.25 * (np.clip(goal_middle, 0.36, 0.78) - goal_middle)
    ends = np.interp(its.tones, [dark, middle, bright], [goal_dark, goal_middle, goal_bright])
    lab = oklab(colours)
    pale = np.exp(-((np.hypot(lab[:, 1], lab[:, 2]) / 0.06) ** 2)) * lab[:, 0]
    cast = (lab[:, 1:] * pale[:, None]).sum(0) / max(pale.sum(), 1e-6) if pale.mean() > 0.05 else np.zeros(2)
    made = _fitted(colours, Nature(ends, its.casts - 0.3 * cast, its.full), _TIDY, _ENDS)
    return {**made, "saturation": max(made["saturation"], _LIVELIER if 0.01 < its.full < 0.07 else 0)}


def like(picture: np.ndarray, other: np.ndarray) -> dict[str, float]:
    """The colours of another picture. Its hues come whole; its light only as far as this picture can go without losing what it shows."""
    colours = seen(picture)
    its, theirs = nature(colours), nature(seen(other))
    way = theirs.casts - its.casts
    far = np.hypot(*way.T)[:, None]
    casts = its.casts + way * np.minimum(1, _FAR / np.maximum(far, 1e-6))
    return _fitted(colours, Nature(its.tones + 0.35 * (theirs.tones - its.tones), casts, its.full + 0.7 * (theirs.full - its.full)), {name: (-far, far) for name, far in _LIKE.items()})


def _fitted(colours: np.ndarray, goal: Nature, reach: dict[str, tuple[float, float]], at_tones: tuple[float, ...] = _AT) -> dict[str, float]:
    """`reach` says how far each number may go. A tone is looked for as a point on its disc, because a hue has no end."""
    from scipy.optimize import least_squares

    plain, tones = [name for name in _EFFORT if reach.get(name)], [tone for tone in numbers.TONES if reach.get(f"{tone}_strength")]
    ends = np.array([*(reach[name] for name in plain), *((-far / 2**0.5, far / 2**0.5) for tone in tones for far in [reach[f"{tone}_strength"][1]] * 2)]).T
    effort = np.array([*(_EFFORT[name] for name in plain), *[_TONE_EFFORT] * (2 * len(tones))])

    def said(at: np.ndarray) -> dict[str, float]:
        made = dict(zip(plain, at.tolist()))
        for tone, (across, down) in zip(tones, at[len(plain) :].reshape(-1, 2)):
            made[f"{tone}_hue"], made[f"{tone}_strength"] = float(np.degrees(np.arctan2(down, across)) % 360), float(np.hypot(across, down))
        return made

    def apart(at: np.ndarray) -> np.ndarray:
        now = nature(rule.graded(colours, said(at)), at_tones)
        return np.concatenate([_LIGHT * (now.tones - goal.tones), _HUE * (now.casts - goal.casts).ravel(), [_FULL * (now.full - goal.full)], effort * at])

    found = least_squares(apart, np.full(len(effort), 0.01), bounds=(ends[0], ends[1]), diff_step=0.02, max_nfev=30)
    return _even(said(found.x))


def _even(said: dict[str, float]) -> dict[str, float]:
    """As a person would write them down. A hair's breadth is nothing."""
    made = {name: round(value) % 360 if name.endswith("_hue") else round(value, 2) for name, value in numbers.read(said).items()}
    return {name: 0 if name in numbers.TURNED and abs(value) < 0.02 else value for name, value in made.items()}


