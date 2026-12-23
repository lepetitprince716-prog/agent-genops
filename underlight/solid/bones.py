"""Bones that bend. The poses are those of the grey people on the stage, so whoever is posed there can be one's own figure."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from functools import lru_cache
from typing import Any

import numpy as np

from .form import places, welded
from .glb import Solid

SHOWN = ("walk", "wave", "reach_up", "sit", "crouch", "run")
_LIMBS = {"Arm": ("arm", "elbow"), "ForeArm": ("elbow", "hand"), "UpLeg": ("leg", "knee"), "Leg": ("knee", "foot")}
_TORSO = {"Hips": "hips", "Neck": "neck", "Head": "head"}
_AFTER = {"Arm": "ForeArm", "ForeArm": "Hand", "UpLeg": "Leg", "Leg": "Foot"}
_VROID = {"UpperArm": "Arm", "LowerArm": "ForeArm", "UpperLeg": "UpLeg", "LowerLeg": "Leg", "Hand": "Hand", "Foot": "Foot"}


def roles(solid: Solid) -> dict[str, int]:
    """Which bone is what, in the words of Mixamo without its prefix. Mixamo and VRoid names are known."""
    found: dict[str, int] = {}
    for number, bone in enumerate(solid.bones):
        name = re.sub(r"^mixamorig\d*[:_]?", "", bone.name)
        if vroid := re.fullmatch(r"J_Bip_([CLR])_(\w+)", bone.name):
            side, part = {"L": "Left", "R": "Right", "C": ""}[vroid[1]], vroid[2]
            name = side + _VROID.get(part, part) if side else {"UpperChest": "Spine2", "Chest": "Spine1"}.get(part, part)
        found.setdefault(name, number)
    return found


def bends(solid: Solid) -> bool:
    """Whether arms, legs and a middle were found, so that a pose means something."""
    return {"Hips", *(f"{side}{limb}" for side in ("Left", "Right") for limb in _LIMBS)} <= {*roles(solid)} if solid.bones else False


_SQUAT = {"leg": [95, 22, 10], "knee": [115, 0], "foot": [-20, 0], "arm": [78, 28, -51], "elbow": [41, 0], "hand": [4, 0]}
_GENTLER: dict[str, dict[str, list[float]]] = {
    "wave": {"right_arm": [33, 62, 44], "right_elbow": [93, 0]},
    "crouch": {"hips": [22, 0, 0], "waist": [14, 0, 0], "chest": [6, 0, 0], "neck": [-14, 0, 0], "head": [-14, 0, 0], **{f"{side}_{limb}": turns for side in ("left", "right") for limb, turns in _SQUAT.items()}},
}
"""Where the stage's own pose asks more than a made skin can do: an upper arm above the shoulder tears the armpit, and thick knees swallow hands that lie between them."""


@lru_cache(maxsize=None)
def _figure(pose: str) -> Any:
    from ..stage.setting import figure_in

    return figure_in(pose, _GENTLER.get(pose))


def poses(solid: Solid) -> dict[str, dict[str, list[float]]]:
    """For every pose the turn of each bone that moves, nine numbers row by row, in the space of the thing."""
    return {pose: {name: [round(float(value), 5) for value in turn.ravel()] for name, turn in _turned(solid, pose).items()} for pose in SHOWN} if bends(solid) else {}


def marked(solid: Solid, pose: str) -> str:
    """A few letters that change when the pose does, for the name of a file that is frozen in it."""
    return hashlib.sha256(json.dumps(poses(solid)[pose], sort_keys=True).encode()).hexdigest()[:4]


def turns(given: dict[str, list[float]]) -> dict[str, np.ndarray]:
    return {name: np.array(nine, float).reshape(3, 3) for name, nine in given.items()}


def _turned(solid: Solid, pose: str) -> dict[str, np.ndarray]:
    figure, known = _figure(pose), roles(solid)
    whose = {number: name for name, number in known.items()}
    rest = np.linalg.inv(solid.rests)[:, :3, 3]
    chest = max((name for name in known if name.startswith("Spine")), default="")
    stands, found = {-1: np.eye(3)}, {}
    for number in _downwards(solid):
        bone, name = solid.bones[number], whose.get(number, "")
        above = stands[bone.before]
        own = np.eye(3)
        side, limb = ("left", name[4:]) if name.startswith("Left") else ("right", name[5:]) if name.startswith("Right") else ("", "")
        if name in _TORSO or name == chest:
            own = above.T @ figure.frames[_TORSO.get(name, "chest")]
        elif limb == "Foot":
            own = above.T @ figure.frames[f"{side}_foot"]
        elif limb in _LIMBS:
            after = known.get(name[: -len(limb)] + _AFTER[limb])
            one, two = (figure.places[f"{side}_{joint}"] for joint in _LIMBS[limb])
            own = _between((rest[after] if after is not None else _middle(solid, number)) - rest[number], above.T @ (two - one))
        stands[number] = above @ own
        if np.abs(own - np.eye(3)).max() > 1e-4:
            found[bone.name] = own
    return found


def _middle(solid: Solid, bone: int) -> np.ndarray:
    """Where the skin of a bone lies. A paw without a joint of its own belongs to the arm, and nothing else tells where that arm ends."""
    share = np.where(solid.held_by == bone, solid.held, 0).sum(1)
    return share @ solid.points / max(float(share.sum()), 1e-9)


def named(solid: Solid) -> Solid:
    """With three joints in an arm the model calls them collar bone, upper arm and forearm, also where they are shoulder, elbow and wrist.
    A collar bone begins beside the neck, a shoulder where the body ends."""
    known, rest = roles(solid), np.linalg.inv(solid.rests)[:, :3, 3]
    new = {}
    for side in ("Left", "Right"):
        collar, arm, fore = (known.get(side + limb) for limb in ("Shoulder", "Arm", "ForeArm"))
        if None in (collar, arm, fore) or side + "Hand" in known or abs(rest[collar, 0] - rest[known["Hips"], 0]) < 0.07 * solid.size[1]:
            continue
        new.update({number: solid.bones[number].name.removesuffix(before) + after for number, before, after in ((collar, "Shoulder", "Arm"), (arm, "Arm", "ForeArm"), (fore, "ForeArm", "Hand"))})
    return replace(solid, bones=tuple(replace(bone, name=new.get(number, bone.name)) for number, bone in enumerate(solid.bones))) if new else solid


def eased(solid: Solid) -> Solid:
    """Where a sleeve touches the side the model often makes them one skin, and there it goes over from arm to body within a hair's breadth.
    Raised, that hair's breadth is pulled out to a flap from elbow to belt. So around such places the bones share the skin more evenly."""
    from scipy.sparse import coo_matrix
    from scipy.spatial import cKDTree

    known, high = roles(solid), float(solid.size[1])
    share = np.zeros((len(solid.points), len(solid.bones)))
    np.add.at(share, (np.arange(len(share))[:, None], solid.held_by), solid.held)
    (points, faces), (first, where) = welded(solid), places(solid)
    mine = share[first] / np.maximum(share[first].sum(1, keepdims=True), 1e-9)
    one, two = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]).T
    far = np.maximum(np.linalg.norm(points[one] - points[two], axis=1), 1e-9) / high
    fast, loose = np.zeros(len(points), bool), np.ones(len(points), bool)
    loose[faces] = False
    for side in ("Left", "Right"):
        arm = mine[:, [known[name] for limb in ("Arm", "ForeArm", "Hand") if (name := side + limb) in known]].sum(1)
        steep = np.abs(arm[one] - arm[two]) / far > _STEEP
        fast[one[steep]] = fast[two[steep]] = True
    if not fast.any():
        return solid
    near = np.flatnonzero(~loose & (cKDTree(points[fast]).query(points, distance_upper_bound=_AROUND * high)[0] < np.inf))
    beside = coo_matrix((np.ones(2 * len(one)), (np.r_[one, two], np.r_[two, one])), (len(points),) * 2).tocsr()[near]
    beside = beside.multiply(1 / beside.sum(1)).tocsr()
    for _ in range(_ROUNDS):
        mine[near] = (mine[near] + beside @ mine) / 2
    changed = np.isin(where, near)
    most = np.argsort(-mine[where[changed]], axis=1)[:, :4]
    held_by, held = solid.held_by.copy(), solid.held.copy()
    held_by[changed], held[changed] = most, np.take_along_axis(mine[where[changed]], most, 1)
    return replace(solid, held_by=held_by, held=(held / np.maximum(held.sum(1, keepdims=True), 1e-9)).astype(np.float32))


_STEEP, _AROUND, _ROUNDS = 15, 0.06, 150
"""Going over completely within a fifteenth of its height is steep. What is eased lies within this share of it."""


def _downwards(solid: Solid) -> list[int]:
    order, waiting = [], [number for number, bone in enumerate(solid.bones) if bone.before < 0]
    while waiting:
        number = waiting.pop()
        order.append(number)
        waiting += [other for other, bone in enumerate(solid.bones) if bone.before == number]
    return order


def _between(one: np.ndarray, two: np.ndarray) -> np.ndarray:
    """The shortest turn that brings one way onto the other."""
    one, two = one / (np.linalg.norm(one) or 1), two / (np.linalg.norm(two) or 1)
    axis, along = np.cross(one, two), float(one @ two)
    if along < -0.9999:
        axis = np.cross(one, (1, 0, 0) if abs(one[0]) < 0.9 else (0, 1, 0))
        axis /= np.linalg.norm(axis)
        return 2 * np.outer(axis, axis) - np.eye(3)
    cross = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + cross + cross @ cross / (1 + along)
