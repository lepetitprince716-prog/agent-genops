"""A jointed figure: where its joints are, and its skin. `desk/page/stage/figure.js` does the same for the page; a test compares them.

Joints turn in words a person would use, in degrees. Straight and at zero, the figure stands with its arms down and looks along z.
Arms and legs: [forward, out to the side, turned outward]. Elbow and knee: [bend, turned outward]. Hand: [bend to the palm, to the thumb].
Foot: [toes down, toes outward]. Body, hips, waist, chest, neck, head: [forward, to its own left, turned to its own left].
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    Turns = dict[str, list[float]]

TRUNK = ("body", "hips", "waist", "chest", "neck", "head")
LIMBS = ("arm", "elbow", "hand", "leg", "knee", "foot")
JOINTS = (*TRUNK, *(f"{side}_{limb}" for side in ("left", "right") for limb in LIMBS))
SIZES = {name: 2 if name.split("_")[-1] in ("elbow", "knee", "hand", "foot") else 3 for name in JOINTS}
_BEFORE = {"hips": "body", "waist": "hips", "chest": "waist", "neck": "chest", "head": "neck", "arm": "chest", "elbow": "arm", "hand": "elbow", "leg": "body", "knee": "leg", "foot": "knee"}
_HANGS_ON = {"leg": "hips"}
_HANGING = ("arm", "thumb", "leg", "sole")
_TUBES = (("torso", ""), ("head", ""), ("nose", ""), *((name, side) for side in ("left", "right") for name in _HANGING))


@lru_cache(maxsize=None)
def body() -> dict:
    return json.loads((Path(__file__).with_name("body.json")).read_text(encoding="utf-8"))


def about(axis: int, degrees: float) -> np.ndarray:
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return np.array([[[1, 0, 0], [0, c, -s], [0, s, c]], [[c, 0, s], [0, 1, 0], [-s, 0, c]], [[c, -s, 0], [s, c, 0], [0, 0, 1]]][axis], float)


def turned(joint: str, given: list[float]) -> np.ndarray:
    side, _, limb = joint.rpartition("_")
    out = -1 if side == "right" else 1
    a, b, c = [*given, 0, 0, 0][:3]
    if limb in ("arm", "leg"):
        return about(0, -a) @ about(2, out * b) @ about(1, out * c)
    if limb == "elbow":
        return about(0, -a) @ about(1, out * b)
    if limb == "knee":
        return about(0, a) @ about(1, out * b)
    if limb == "hand":
        return about(2, -out * a) @ about(0, -b)
    if limb == "foot":
        return about(1, out * b) @ about(0, a)
    return about(1, c) @ about(0, a) @ about(2, -b)


def build_of(build: str, height: float) -> tuple[dict[str, np.ndarray], float]:
    """Joints for a figure of this height in metres, and how much larger its head is than a grown person's. Small people have large heads and short legs."""
    small = min(max((1.62 - height) / 0.6, 0), 1)
    places = {name: np.array(place, float) for name, place in body()["builds"][build]["joints"].items()}
    legs = 1 - 0.09 * small
    for name, place in places.items():
        place[1] = place[1] * legs if name in ("foot", "knee", "leg", "hips") else place[1] - 53 * (1 - legs)
    return places, 1 + 0.38 * small


class Figure:
    """The figure set into a pose. `places` and `frames` are the joints; `points`, `faces` the skin; `seat` which points it sits on."""

    def __init__(self, build: str, height: float, turns: Turns):
        self.build, self.height = build, height
        rest, self.big = build_of(build, height)
        tall = rest["head"][1] + 12 * self.big
        self.scale = height / tall
        self.rest = rest
        self.frames = {"body": turned("body", turns.get("body", [0, 0, 0]))}
        self.places = {"body": np.zeros(3)}
        for name in JOINTS[1:]:
            side, _, limb = name.rpartition("_")
            before = _of(side, _BEFORE[limb])
            self.frames[name] = self.frames[before] @ turned(name, turns.get(name, []))
            on = _of(side, _HANGS_ON.get(limb, _BEFORE[limb]))
            self.places[name] = np.zeros(3) if name == "hips" else self.places[on] + self.frames[on] @ (self._rest(side, limb) - self._rest(side, on.rpartition("_")[2]))
            if limb == "arm":
                self.places[name] = self.places[name] + self.frames["chest"] @ self._shrug(side, self.frames["chest"].T @ self.frames[name])
        self._skin()

    def _rest(self, side: str, limb: str) -> np.ndarray:
        place = self.rest[limb] * self.scale
        return place * (-1, 1, 1) if side == "right" else place

    def _shrug(self, side: str, arm: np.ndarray) -> np.ndarray:
        """A raised arm takes the shoulder along, up and towards the neck."""
        raised = max(0.0, 0.5 - arm[1, 1] * 0.5 - 0.25) / 0.75
        return np.array([(-1 if side == "right" else 1) * -2.2, 4.4, 0]) * raised * self.scale

    def _skin(self) -> None:
        parts = body()["builds"][self.build]
        points, faces, seat, count = [], [], [], 0
        for name, side in _TUBES:
            rings = parts[name]
            made = self._tube(rings, side, name == "sole")
            points.append(made)
            faces.append(_joined(len(rings), body()["sides"], name in _HANGING) + count)
            count += len(made)
            seat += [_sits(ring) for ring in rings for _ in range(body()["sides"])] + [False, False]
        self.points, self.faces = np.concatenate(points), np.concatenate(faces)
        self.seat = np.array(seat)

    def _tube(self, rings: list, side: str, sole: bool) -> np.ndarray:
        sides, out = body()["sides"], -1 if side == "right" else 1
        around = np.arange(sides) * 2 * np.pi / sides
        across, along = np.cos(around), np.sin(around)
        made = []
        for n, (bone, *ring) in enumerate(rings):
            joint = _of(side, bone)
            frame, place = self.frames[joint], self.places[joint]
            scale = self.scale * (self.big if bone in ("head", "neck") else 1)
            if sole:
                z, x, y, wide, up, down = ring
                middle, reaches = np.array([out * x, y, z]), np.stack([wide * across, np.where(along > 0, up, down) * along, 0 * along], 1)
            else:
                y, x, z, wide, front, back = ring
                middle, reaches = np.array([out * x, y, z]), np.stack([wide * across, 0 * along, np.where(along > 0, front, back) * along], 1)
            middle = place + frame @ middle * scale
            near = [_of(side, rings[other][0]) for other in (n - 1, n + 1) if 0 <= other < len(rings) and rings[other][0] != bone]
            if near and not sole:
                bent = self.places[max(joint, near[0], key=_depth)]
                frame = _between(frame, self.frames[near[0]], np.linalg.norm(middle - bent) / (self.scale * 100))
            made.append(middle + reaches * scale @ frame.T)
        return np.concatenate([*made, made[0].mean(0, keepdims=True), made[-1].mean(0, keepdims=True)])

    def weights(self) -> dict[str, list[tuple[float, list[int]]]]:
        """For a program that bends skins itself: how much every point follows which joint. Asked of a figure that stands straight."""
        parts, sides = body()["builds"][self.build], body()["sides"]
        found: dict[str, list[tuple[float, list[int]]]] = {}
        start = 0
        for name, side in _TUBES:
            rings = parts[name]
            for n, (bone, *ring) in enumerate(rings):
                joint, points = _of(side, bone), [*range(start + n * sides, start + (n + 1) * sides)]
                points += [start + len(rings) * sides + end for end, last in enumerate((0, len(rings) - 1)) if n == last]
                near = [_of(side, rings[other][0]) for other in (n - 1, n + 1) if 0 <= other < len(rings) and rings[other][0] != bone]
                middle = self.places[joint] + np.array([0, ring[0] * self.scale, 0])
                share = _share(np.linalg.norm(middle - self.places[max(joint, near[0], key=_depth)]) / (self.scale * 100)) if near and name != "sole" else 0
                found.setdefault(joint, []).append((round(1 - share, 3), points))
                if share:
                    found.setdefault(near[0], []).append((round(share, 3), points))
            start += len(rings) * sides + 2
        return found


def before(joint: str) -> str:
    """The joint this one is turned from, or nothing for the whole body."""
    side, _, limb = joint.rpartition("_")
    return _of(side, _BEFORE[limb]) if limb in _BEFORE else ""


def _of(side: str, limb: str) -> str:
    return f"{side}_{limb}" if limb in LIMBS else limb


def _sits(ring: list) -> bool:
    return ring[0] == "hips" or ring[0] == "leg" and ring[1] > -5


def _depth(joint: str) -> int:
    limb, steps = joint.rpartition("_")[2], 0
    while limb in _BEFORE:
        limb, steps = _BEFORE[limb], steps + 1
    return steps


def _share(away: float) -> float:
    return 0.5 * max(0.0, 1 - away / 0.09)


def _between(frame: np.ndarray, other: np.ndarray, away: float) -> np.ndarray:
    """A ring near a joint looks half the way over to the next bone, so that the skin bends instead of breaking."""
    share = _share(away)
    mixed = frame * (1 - share) + other * share
    up = mixed[:, 1] / np.linalg.norm(mixed[:, 1])
    across = mixed[:, 0] - up * (mixed[:, 0] @ up)
    across = across / np.linalg.norm(across)
    return np.stack([across, up, np.cross(across, up)], 1)


@lru_cache(maxsize=None)
def _joined(rings: int, sides: int, downward: bool) -> np.ndarray:
    ring, step = (grid.ravel() for grid in np.meshgrid(np.arange(rings - 1), np.arange(sides), indexing="ij"))
    here, beside = ring * sides + step, ring * sides + (step + 1) % sides
    turn, after = np.arange(sides), (np.arange(sides) + 1) % sides
    first, last, end = np.full(sides, rings * sides), np.full(sides, rings * sides + 1), (rings - 1) * sides
    faces = np.concatenate([
        np.stack([here, here + sides, beside], 1), np.stack([beside, here + sides, beside + sides], 1),
        np.stack([first, turn, after], 1), np.stack([last, end + after, end + turn], 1),
    ])
    return faces[:, ::-1] if downward else faces


def reach(figure: Figure, limb: str, to: np.ndarray) -> Turns:
    """The turns that bring a hand or a foot to a place beside the figure's middle, as near as it gets. The elbow or knee stays on the side where it is."""
    side, _, end = limb.rpartition("_")
    first, middle = ("arm", "elbow") if end == "hand" else ("leg", "knee")
    root, joint = figure.places[f"{side}_{first}"], figure.places[f"{side}_{middle}"]
    upper, lower = np.linalg.norm(joint - root), np.linalg.norm(figure.places[limb] - joint)
    way = to - root
    far = min(max(np.linalg.norm(way), abs(upper - lower) + 0.02, 0.05), (upper + lower) * 0.998)
    way = way / (np.linalg.norm(way) or 1)
    hint = joint - root
    hint = hint - way * (hint @ way)
    if np.linalg.norm(hint) < 0.01:
        hint = figure.frames["chest" if end == "hand" else "body"] @ np.array([(-0.5 if side == "right" else 0.5) if end == "hand" else 0, -0.6 if end == "hand" else 0, -0.6 if end == "hand" else 1.0])
        hint = hint - way * (hint @ way)
    hint = hint / np.linalg.norm(hint)
    along = (upper**2 + far**2 - lower**2) / (2 * far)
    bent = way * along + hint * np.sqrt(max(upper**2 - along**2, 0))
    return turned_along(figure, side, end, bent, way * far - bent)


def turned_along(figure: Figure, side: str, end: str, upper: np.ndarray, lower: np.ndarray) -> Turns:
    """The turns of an arm (`end` is hand) or a leg whose two bones lie along these ways, measured from the figure's own chest or body."""
    first, middle = ("arm", "elbow") if end == "hand" else ("leg", "knee")
    up = -upper / (np.linalg.norm(upper) or 1)
    front = lower - up * (lower @ up)
    before = figure.frames["chest" if end == "hand" else "body"]
    if np.linalg.norm(front) < 0.02 * (np.linalg.norm(lower) or 1):  # stretched out, the bend says nothing about which way the limb is turned
        front = before[:, 2] - up * (before[:, 2] @ up) if abs(before[:, 2] @ up) < 0.95 else before[:, 1] - up * (before[:, 1] @ up)
    else:
        front = front * (1 if end == "hand" else -1)
    front = front / (np.linalg.norm(front) or 1)
    bend = np.degrees(np.arccos(np.clip(lower @ -up / (np.linalg.norm(lower) or 1), -1, 1)))
    kept = turn_of(figure.frames[f"{side}_{first}"].T @ figure.frames[f"{side}_{middle}"], middle, side)
    return {f"{side}_{first}": turn_of(before.T @ np.stack([np.cross(up, front), up, front], 1), first, side), f"{side}_{middle}": [round(float(bend), 1), kept[1]]}


def turn_of(frame: np.ndarray, limb: str, side: str) -> list[float]:
    """The words for a turn: the way back from `turned`."""
    out = -1 if side == "right" else 1
    if limb in ("arm", "leg"):
        aside = np.arcsin(np.clip(-frame[0, 1], -1, 1))
        forward = np.arctan2(-frame[2, 1], frame[1, 1])
        rest = (about(0, -np.degrees(forward)) @ about(2, np.degrees(aside))).T @ frame
        found = [forward, out * aside, out * np.arctan2(rest[0, 2], rest[0, 0])]
    elif limb in ("elbow", "knee"):
        rest = np.arctan2(frame[0, 2], frame[0, 0])
        found = [np.arctan2(-frame[2, 1] if limb == "elbow" else frame[2, 1], frame[1, 1]), out * rest]
    elif limb == "hand":
        found = [-out * np.arctan2(frame[1, 0], frame[0, 0]), -np.arctan2(frame[2, 1], frame[2, 2])]
    elif limb == "foot":
        found = [np.arctan2(-frame[1, 2], frame[1, 1]), out * np.arctan2(-frame[2, 0], frame[0, 0])]
    else:
        found = [np.arcsin(np.clip(-frame[1, 2], -1, 1)), -np.arctan2(frame[1, 0], frame[1, 1]), np.arctan2(frame[0, 2], frame[2, 2])]
    return [round(float(np.degrees(value)), 1) for value in found]
