"""What a grade is: numbers a person can turn. At rest all of them are zero, and nothing changes."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

LIMITS = {"exposure": (-2, 2), "contrast": (-1, 1), "warmth": (-1, 1), "tint": (-1, 1), "saturation": (-1, 1)}
TONES = ("shadows", "midtones", "highlights")
for _tone in TONES:
    LIMITS |= {f"{_tone}_hue": (0, 360), f"{_tone}_strength": (0, 1)}
NAMES = (*LIMITS,)
REST = dict.fromkeys(NAMES, 0.0)
TURNED = tuple(name for name in NAMES if not name.endswith("_hue"))


def read(given: Mapping[str, Any]) -> dict[str, float]:
    """Every number, within its limits. What was not said rests."""
    return {name: min(max(float(given.get(name) or 0), low), high) for name, (low, high) in LIMITS.items()}


def rests(numbers: Mapping[str, float]) -> bool:
    """A hue without strength does nothing."""
    return all(abs(numbers.get(name, 0)) < 1e-6 for name in TURNED)
