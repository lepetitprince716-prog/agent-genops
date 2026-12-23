"""Bones that bend. The poses are those of the grey people on the stage, so whoever is posed there can be one's own figure."""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

import numpy as np

from .glb import Solid

SHOWN = ("walk", "wave", "reach_up", "sit", "crouch", "run")
_LIMBS = {"Arm": ("arm", "elbow"), "ForeArm": ("elbow", "hand"), "UpLeg": ("leg", "knee"), "Leg": ("knee", "foot")}
_TORSO = {"Hips": "hips", "Neck": "neck", "Head": "head"}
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


@lru_cache(maxsize=None)
def _figure(pose: str) -> Any:
    from ..stage.setting import figure_in

    return figure_in(pose)


def poses(solid: Solid) -> dict[str, dict[str, list[float]]]:
    """For every pose the turn of each bone that moves, nine numbers row by row, in the space of the thing."""
    return {pose: {name: [round(float(value), 5) for value in turn.ravel()] for name, turn in _turned(solid, pose).items()} for pose in SHOWN} if bends(solid) else {}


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
        elif limb in _LIMBS and (after := known.get(name.replace(limb, {"Arm": "ForeArm", "ForeArm": "Hand", "UpLeg": "Leg", "Leg": "Foot"}[limb]))) is not None:
            one, two = (figure.places[f"{side}_{joint}"] for joint in _LIMBS[limb])
            own = _between(rest[after] - rest[number], above.T @ (two - one))
        stands[number] = above @ own
        if np.abs(own - np.eye(3)).max() > 1e-4:
            found[bone.name] = own
    return found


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
