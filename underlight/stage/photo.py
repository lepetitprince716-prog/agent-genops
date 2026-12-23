"""A pose out of a photograph or a drawing. A model finds eighteen places of the body, another says what is nearer; here they become the
turns of our figure. A flat picture does not say everything: what points straight at the viewer is guessed from depth and from how
bodies bend."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .figure import JOINTS, Figure, about, turn_of, turned, turned_along

SEEN = 0.3
_ORDER = {"nose": 0, "neck": 1, "right_arm": 2, "right_elbow": 3, "right_hand": 4, "left_arm": 5, "left_elbow": 6, "left_hand": 7, "right_leg": 8, "right_knee": 9, "right_foot": 10,
          "left_leg": 11, "left_knee": 12, "left_foot": 13, "right_eye": 14, "left_eye": 15, "right_ear": 16, "left_ear": 17}
_BONES = [(f"{side}_{one}", f"{side}_{two}") for side in ("left", "right") for one, two in (("arm", "elbow"), ("elbow", "hand"), ("leg", "knee"), ("knee", "foot"))]


@dataclass(frozen=True)
class Pose:
    """`joints` for every joint, how somebody is turned to the viewer, and whether they sit. `sure` is the share of the body that was seen."""

    joints: dict[str, list[float]]
    turn: float
    sits: bool
    sure: float


class NobodySeen(ValueError):
    pass


def pose(points: np.ndarray, score: np.ndarray, depth: np.ndarray | None = None) -> Pose:
    """`points` are the eighteen places in the picture, `depth` a map of the same picture where more is farther."""
    known = {name: score[n] >= SEEN for name, n in _ORDER.items()}
    if not (known["left_arm"] and known["right_arm"]) or not (known["left_leg"] or known["right_leg"] or known["nose"]):
        raise NobodySeen
    flat = {name: np.array([points[n][0], -points[n][1]], float) for name, n in _ORDER.items()}
    straight = Figure("woman", 1.0, {})
    long = {pair: float(np.linalg.norm(straight.places[pair[1]] - straight.places[pair[0]])) for pair in _BONES}
    middle = (flat["left_arm"] + flat["right_arm"]) / 2
    hips = np.mean([flat[name] for name in ("left_leg", "right_leg") if known[name]] or [middle - (0, np.linalg.norm(flat["left_arm"] - flat["right_arm"]) * 1.5)], 0)
    trunk = float(np.linalg.norm((straight.places["left_arm"] - straight.places["left_leg"]) * (0, 1, 1)))
    ratios = sorted([np.linalg.norm(middle - hips) / trunk, *(np.linalg.norm(flat[two] - flat[one]) / long[one, two] for one, two in _BONES if known[one] and known[two])], reverse=True)
    scale = float(np.mean(ratios[:2]))  # nothing looks longer than it is, so the longest are the ones that lie flat in the picture
    far = _Far(flat, points, known, depth, scale)

    face_on = 1 if (flat["left_arm"] - flat["right_arm"])[0] >= 0 else -1
    if known["nose"] and known["left_ear"] and known["right_ear"]:
        face_on = 1 if flat["left_ear"][0] >= flat["right_ear"][0] else -1
    across = _level(flat["right_arm"], flat["left_arm"], scale, 2 * abs(straight.places["left_arm"][0]), far.sign("right_arm", "left_arm", _side_seen(flat, known)), least=0.45)
    up = _level(hips, middle, scale, trunk, far.between(("left_leg", "right_leg"), ("left_arm", "right_arm"), 1.0 if face_on > 0 else -1.0))
    chest = _frame(across, up)
    pelvis = _frame(_level(flat["right_leg"], flat["left_leg"], scale, 2 * abs(straight.places["left_leg"][0]), np.sign(across[2]) or 1), up) if known["left_leg"] and known["right_leg"] else chest
    lies = up[1] / np.linalg.norm(up) < 0.55
    turn = float(np.degrees(np.arctan2(chest[0, 2], chest[2, 2]))) if not lies else 0.0
    upright = about(1, turn)
    body = upright.T @ pelvis if lies else np.eye(3)
    joints: dict[str, list[float]] = {name: [0.0, 0.0, 0.0] for name in ("body", "hips", "waist", "chest", "neck", "head")}
    if lies:
        joints["body"] = turn_of(body, "body", "")
    pelvis_own, chest_own = body.T @ upright.T @ pelvis, body.T @ upright.T @ chest
    joints["hips"] = [0.0, *turn_of(pelvis_own, "hips", "")[1:]]
    here = Figure("woman", 1.0, joints)
    bent = turn_of((here.frames["body"] @ turned("hips", joints["hips"])).T @ here.frames["body"] @ chest_own, "chest", "")
    joints["waist"] = [round(value * 0.55, 1) for value in bent]
    here = Figure("woman", 1.0, joints)
    joints["chest"] = turn_of(here.frames["waist"].T @ upright.T @ chest, "chest", "")
    here = Figure("woman", 1.0, joints)
    joints |= _head(flat, known, scale, upright.T, here)
    for side in ("left", "right"):
        for end, first, second in (("hand", "arm", "elbow"), ("foot", "leg", "knee")):
            one, two, three = (f"{side}_{part}" for part in (first, second, end))
            if not (known[one] and known[two]):
                joints |= {one: [4.0, 8.0, 0.0] if end == "hand" else [0.0, 3.0, 5.0], two: [12.0 if end == "hand" else 3.0, 0.0]}
                continue
            forward = upright @ here.frames["chest" if end == "hand" else "body"][:, 2]
            upper = _level(flat[one], flat[two], scale, long[one, two], far.sign(one, two, np.sign(forward[2]) or 1))
            lower = upper.copy()
            if known[three]:
                bends = forward if end == "hand" else -forward
                lower = _level(flat[two], flat[three], scale, long[two, three], far.sign(two, three, np.sign(bends[2]) or 1))
            joints |= turned_along(here, side, end, upright.T @ upper, upright.T @ lower)
        joints[f"{side}_hand"] = [6.0, 0.0]
        joints[f"{side}_foot"] = [round(joints[f"{side}_leg"][0] - joints[f"{side}_knee"][0], 1), 6.0] if not lies and abs(joints[f"{side}_leg"][0] - joints[f"{side}_knee"][0]) < 50 else [25.0, 0.0]
    sits = not lies and all(joints[f"{side}_leg"][0] > 24 and 45 < joints[f"{side}_knee"][0] < 118 for side in ("left", "right"))
    return Pose({name: [round(float(value), 1) for value in joints[name]] for name in JOINTS}, round(turn, 1), sits, round(float(np.mean([known[name] for name in _ORDER])), 2))


def largest(frame: dict[str, Any], depth: np.ndarray | None) -> Pose | None:
    """The pose of whoever is largest in the picture, or None when nobody was made out."""
    people = [np.array(one["pose_keypoints_2d"], float).reshape(-1, 3) for one in frame["people"]]
    for places in sorted(people, key=lambda one: -float(np.ptp(one[one[:, 2] >= SEEN, :2], 0).prod()) if (one[:, 2] >= SEEN).any() else 0):
        try:
            return pose(places[:, :2], places[:, 2], depth)
        except NobodySeen:
            continue
    return None


def file_of(data: Path, name: str) -> Path:
    return data / "poses" / f"{name}.json"


def keep(data: Path, name: str, found: Pose | None) -> None:
    from ..hub import places

    if not name.isalnum():
        raise ValueError("a pose is kept under a plain name")
    file_of(data, name).parent.mkdir(parents=True, exist_ok=True)
    places.write(file_of(data, name), json.dumps(asdict(found) if found else {}))


class _Far:
    """Which end of a bone is nearer: from the map of depth where it is clear, else what is likely."""

    def __init__(self, flat: dict[str, np.ndarray], points: np.ndarray, known: dict[str, bool], depth: np.ndarray | None, scale: float):
        self.at: dict[str, float] = {}
        if depth is None:
            return
        height, width = depth.shape
        for name, n in _ORDER.items():
            x, y = points[n]
            if known[name] and 0 <= x < width and 0 <= y < height:
                reach = max(1, round(scale * 0.012))
                piece = depth[max(0, int(y) - reach): int(y) + reach + 1, max(0, int(x) - reach): int(x) + reach + 1]
                self.at[name] = float(np.median(piece))
        body = [value for value in self.at.values() if np.isfinite(value)]
        self.clear = 0.012 * float(np.median(body)) if body else np.inf

    def sign(self, one: str, two: str, likely: float) -> float:
        """1 when the second place is nearer to the viewer."""
        return self._told(self.at.get(one), self.at.get(two), likely)

    def between(self, ones: tuple[str, ...], twos: tuple[str, ...], likely: float) -> float:
        first, second = ([self.at[name] for name in names if name in self.at] for names in (ones, twos))
        return self._told(float(np.mean(first)) if first else None, float(np.mean(second)) if second else None, likely)

    def _told(self, one: float | None, two: float | None, likely: float) -> float:
        if one is None or two is None or not abs(one - two) > self.clear:
            return float(likely)
        return 1.0 if two < one else -1.0


def _side_seen(flat: dict[str, np.ndarray], known: dict[str, bool]) -> float:
    """Somebody whose nose lies towards their left shoulder is turned so that the left one is farther away."""
    if not known["nose"]:
        return 1.0
    left, right = flat["left_arm"][0], flat["right_arm"][0]
    if abs(left - right) < 1e-6:
        return -1.0 if flat["nose"][0] > left else 1.0
    return -1.0 if (flat["nose"][0] - (left + right) / 2) / (left - right) > 0 else 1.0


def _level(one: np.ndarray, two: np.ndarray, scale: float, long: float, nearer: float, least: float = 0.3) -> np.ndarray:
    """The way from one place to the other in space: what is missing of its length goes towards the viewer or away."""
    flat = (two - one) / scale
    missing = np.sqrt(max(long**2 - float(flat @ flat), 0))
    if missing < least * long:  # a bone that looks a twentieth shorter lies flat: the measure is no better than that
        missing = 0.0
    way = np.array([flat[0], flat[1], missing * nearer])
    return way / (np.linalg.norm(way) or 1) * long


def _frame(across: np.ndarray, up: np.ndarray) -> np.ndarray:
    up = up / np.linalg.norm(up)
    across = across - up * (across @ up)
    across = across / (np.linalg.norm(across) or 1)
    return np.stack([across, up, np.cross(across, up)], 1)


def _head(flat: dict[str, np.ndarray], known: dict[str, bool], scale: float, back: np.ndarray, here: Figure) -> dict[str, list[float]]:
    ears = [name for name in ("left_ear", "right_ear") if known[name]]
    if not known["nose"] or not ears:
        return {}
    half = 0.044
    if len(ears) == 2:
        across = (flat["left_ear"] - flat["right_ear"]) / scale / (2 * half)
        middle = (flat["left_ear"] + flat["right_ear"]) / 2
    else:
        across = np.array([0.35, 0.0])
        middle = flat[ears[0]]
    ahead = (flat["nose"] - middle) / scale / 0.075
    aside = float(np.clip(ahead[0], -0.97, 0.97)) if len(ears) == 2 else float(np.sign(ahead[0]) * 0.8)
    looks = np.array([aside, float(np.clip(ahead[1] + 0.12, -0.8, 0.8)), 0.0])
    looks[2] = np.sqrt(max(1 - looks @ looks, 0.02))
    tilt = float(np.clip(across[1], -0.6, 0.6))
    way = here.frames["chest"].T @ back @ looks
    turn, down = float(np.degrees(np.arctan2(way[0], way[2]))), float(np.degrees(np.arctan2(-way[1], np.hypot(way[0], way[2]))))
    turn, down, lean = np.clip(turn, -85, 85), np.clip(down, -40, 45), -np.degrees(np.arcsin(tilt)) if len(ears) == 2 else 0.0
    return {"neck": [round(down * 0.4, 1), round(lean * 0.3, 1), round(turn * 0.4, 1)], "head": [round(down * 0.6, 1), round(lean * 0.5, 1), round(turn * 0.6, 1)]}
