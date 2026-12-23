"""Lengths, sizes and joins of a clip, in plain numbers."""
from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Any

SHORTEST, LONGEST = 1.0, 5.0
SIZES = {"480p": 832 * 480, "576p": 832 * 576, "720p": 1280 * 720}
MOST_POSES = 8


class NotPoses(ValueError):
    pass


@dataclass(frozen=True)
class Pose:
    """A picture on its place in a row, and the seconds until the next one."""

    picture: str
    seconds: float = 2


def frames(seconds: float, rate: float) -> int:
    """The film is made of one first picture and then four at a time."""
    return max(1, round(seconds * rate / 4)) * 4 + 1


def size(width: int, height: int, pixels: int, step: int) -> tuple[int, int]:
    """The shape of the picture with about this many pixels."""
    scale = sqrt(pixels / (width * height))
    return max(1, round(width * scale / step)) * step, max(1, round(height * scale / step)) * step


def poses(given: Any) -> list[Pose]:
    """Pictures in a row, from JSON or from a list: names, or objects with `picture` and `seconds`."""
    try:
        read = json.loads(given) if isinstance(given, str) else given
        row = [Pose(one) if isinstance(one, str) else Pose(str(one["picture"]), min(max(float(one.get("seconds") or 2), SHORTEST), LONGEST)) for one in read]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise NotPoses(str(error)) from None
    if not 2 <= len(row) <= MOST_POSES or not all(pose.picture for pose in row):
        raise NotPoses(f"2 to {MOST_POSES} pictures are needed, {len(row)} were given")
    return row


def pairs(row: Sequence[Pose], loop: bool) -> list[tuple[int, int, float]]:
    """From which picture to which one, and in how many seconds. A loop goes back to the first."""
    around = [(place, place + 1, row[place].seconds) for place in range(len(row) - 1)]
    return [*around, (len(row) - 1, 0, row[-1].seconds)] if loop else around


def kept(lengths: Sequence[int], loop: bool) -> list[slice]:
    """What stays of each part, so that no picture is seen twice: a part begins with the last picture of the one before, and a loop ends with its first."""
    parts = [slice(1 if place else 0, length) for place, length in enumerate(lengths)]
    if loop and parts:
        parts[-1] = slice(parts[-1].start, lengths[-1] - 1)
    return parts


def hand_over(noise: Sequence[float], at: float) -> int:
    """How many steps the first model takes: those that begin with at least this much noise. Both models get one step at least."""
    return min(max(sum(value >= at for value in noise[:-1]), 1), len(noise) - 2)


def rest(noise: Sequence[float], reached: float) -> list[float]:
    """The steps that are left for the second model, from the noise the first one stopped at."""
    return [reached, *(value for value in noise if value < reached - 1e-4)]
