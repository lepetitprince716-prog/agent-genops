"""Where everything stands. Nothing floats and nobody has to say how high: a thing stands on the floor or on what it was put on."""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

import numpy as np

from .figure import Figure, about, reach
from .scene import Stage, Thing, numbers
from .shapes import boxes, skin, top_at

HAND = 0.062
_AIMS = {"left_hand_on": "left_hand", "right_hand_on": "right_hand", "left_foot_on": "left_foot", "right_foot_on": "right_foot"}


@dataclass(frozen=True)
class Placed:
    """A thing with its middle on `foot`. What is true of its own space becomes true of the stage with `out`."""

    thing: Thing
    foot: np.ndarray
    figure: Figure | None = None

    @property
    def frame(self) -> np.ndarray:
        return about(1, self.thing.turn)

    def out(self, points: np.ndarray) -> np.ndarray:
        return points @ self.frame.T + self.foot

    def back(self, points: np.ndarray) -> np.ndarray:
        return (points - self.foot) @ self.frame

    def joint(self, name: str) -> np.ndarray:
        return self.out(self.figure.places[name])

    @property
    def middle(self) -> np.ndarray:
        return self.joint("chest") if self.figure else self.foot + (0, self.thing.size[1] / 2, 0)

    @property
    def top(self) -> float:
        return float(self.figure.points[:, 1].max() + self.foot[1]) if self.figure else self.foot[1] + self.thing.size[1]


@lru_cache(maxsize=64)
def _figure(build: str, height: float, turns: tuple) -> Figure:
    return Figure(build, height, {name: list(turn) for name, turn in turns})


def figure_in(pose: str, joints: dict[str, list[float]] | None = None) -> Figure:
    """Somebody in one of the poses, for a figure that is not of ours. `joints` are turns of its own."""
    return figure_of(Thing(name="", shape="figure", pose=pose, joints=joints or {}))


def figure_of(thing: Thing) -> Figure:
    return _figure(thing.build, thing.height, tuple(sorted((name, tuple(turn)) for name, turn in thing.turns.items())))


def placed(stage: Stage) -> dict[str, Placed]:
    found: dict[str, Placed] = {}
    for thing in stage.things:
        _place(thing, stage, found, ())
    return {thing.name: found[thing.name] for thing in stage.things}


def _place(thing: Thing, stage: Stage, found: dict[str, Placed], asking: tuple[str, ...]) -> Placed:
    if thing.name in found:
        return found[thing.name]
    under = None
    if thing.on and thing.name not in asking:
        below = stage.thing(thing.on)
        if not below.person and below.name != thing.name:
            under = _place(below, stage, found, (*asking, thing.name))
    x, z = thing.at
    level = 0.0
    if under:
        inside = under.back(np.array([x, 0, z], float) + (0, under.foot[1], 0))
        level = under.foot[1] + top_at(under.thing.shape, under.thing.size, inside[0], inside[2])
    level += thing.up
    if not thing.person:
        found[thing.name] = Placed(thing, np.array([x, level, z], float))
        return found[thing.name]
    figure = figure_of(thing)
    if thing.rests == "seat" and level:
        foot = level - figure.points[figure.seat, 1].min()
        figure = _feet_on_floor(thing, figure, foot)
    else:
        foot = level - figure.points[:, 1].min()
    found[thing.name] = Placed(thing, np.array([x, foot, z], float), figure)
    return found[thing.name]


def _feet_on_floor(thing: Thing, figure: Figure, foot: float) -> Figure:
    """Somebody on a low seat pulls their feet in instead of standing in the floor."""
    turns = {}
    for side in ("left", "right"):
        ankle = figure.places[f"{side}_foot"]
        deep = -(foot + ankle[1] - 0.045 * thing.height)
        if deep > 0.005:
            turns |= reach(figure, f"{side}_foot", ankle + (0, deep, 0))
            turns[f"{side}_foot"] = [0, 0]
    return figure_of(replace(thing, joints={**thing.joints, **turns})) if turns else figure


def wished(stage: Stage, wishes: list[tuple[str, dict[str, Any]]]) -> Stage:
    """Places that were left out, and wishes such as whom somebody faces, once everything is there."""
    given = dict(wishes)
    for name in given:
        thing = stage.thing(name)
        if thing.on:
            stage.thing(thing.on)
            if "settle" in given[name] or not _over(thing, stage.thing(thing.on)):
                stage = _with(stage, replace(thing, at=_spot(thing, stage.thing(thing.on))))
    for name, wish in wishes:
        if "faces" in wish:
            thing = stage.thing(name)
            to = _point(stage, wish["faces"], f"{name}.faces") - np.array([thing.at[0], 0, thing.at[1]])
            stage = _with(stage, replace(thing, turn=round(float(np.degrees(np.arctan2(to[0], to[2]))), 1)))
    for name, wish in wishes:
        for word, limb in _AIMS.items():
            if word in wish:
                stage = _with(stage, hold(stage, name, limb, _point(stage, wish[word], f"{name}.{word}", placed(stage)[stage.thing(name).name].joint(limb.replace("hand", "arm").replace("foot", "leg")))))
        if "looks_at" in wish:
            stage = _with(stage, look(stage, name, _point(stage, wish["looks_at"], f"{name}.looks_at")))
    return stage


def hold(stage: Stage, name: str, limb: str, to: np.ndarray) -> Thing:
    one = placed(stage)[stage.thing(name).name]
    if one.figure is None:
        return one.thing
    figure, target = one.figure, one.back(to)
    root = figure.places[limb.replace("hand", "arm").replace("foot", "leg")]
    way = target - root
    if limb.endswith("hand"):
        target = target - way / (np.linalg.norm(way) or 1) * HAND * one.thing.height
    turns: dict[str, list[float]] = {}
    for _ in range(3):
        turns = reach(figure, limb, target)
        figure = figure_of(replace(one.thing, joints={**one.thing.joints, **turns}))
    return replace(one.thing, joints={**one.thing.joints, **turns})


def look(stage: Stage, name: str, to: np.ndarray) -> Thing:
    """Neck and head share the turn, and neither turns further than a neck does."""
    one = placed(stage)[stage.thing(name).name]
    if one.figure is None:
        return one.thing
    way = one.figure.frames["chest"].T @ (one.back(to) - one.figure.places["head"])
    aside = float(np.clip(np.degrees(np.arctan2(way[0], way[2])), -80, 80))
    down = float(np.clip(np.degrees(np.arctan2(-way[1], np.hypot(way[0], way[2]))), -45, 45))
    return replace(one.thing, joints={**one.thing.joints, "neck": [round(down * 0.4, 1), 0, round(aside * 0.4, 1)], "head": [round(down * 0.6, 1), 0, round(aside * 0.6, 1)]})


def _point(stage: Stage, given: Any, where: str, seen_from: np.ndarray | None = None) -> np.ndarray:
    if isinstance(given, (list, tuple)):
        return np.array(numbers(given, where, 3) if len(given) == 3 else (given[0], 1.2, given[1]), float)
    if str(given).casefold() == "camera":
        return np.array([stage.camera.at[0], stage.camera.height, stage.camera.at[1]])
    one = placed(stage)[stage.thing(str(given)).name]
    if one.figure:
        return one.joint("head") + (0, 0.04 * one.thing.height, 0) if seen_from is None else one.joint("chest")
    if seen_from is None:
        return one.middle
    near = one.back(seen_from)
    half = np.array(one.thing.size) / 2
    return one.out(np.array([np.clip(near[0], -half[0] * 0.8, half[0] * 0.8), half[1] * 2 if near[1] > half[1] * 2 else max(near[1], half[1]), np.clip(near[2], -half[2] * 0.8, half[2] * 0.8)]))


def _over(thing: Thing, below: Thing) -> bool:
    inside = about(1, below.turn).T @ np.array([thing.at[0] - below.at[0], 0, thing.at[1] - below.at[1]])
    return abs(inside[0]) <= below.size[0] / 2 and abs(inside[2]) <= below.size[2] / 2


def leg_room(figure: Figure) -> float:
    """How far behind the edge somebody sits so that knees and heels hang free of it."""
    knees = min(figure.places[f"{side}_knee"][2] for side in ("left", "right"))
    heels = min(figure.places[f"{side}_foot"][2] for side in ("left", "right")) - 0.03 * figure.height
    return min(max(min(knees, heels) - 0.05 * figure.height, 0.04 * figure.height), 0.2 * figure.height)


def _spot(thing: Thing, below: Thing) -> tuple[float, float]:
    """Somebody sits down on the edge they look away from; everything else goes to the middle."""
    middle = np.array([below.at[0], below.at[1]])
    if not (thing.person and thing.rests == "seat"):
        return below.at
    way = np.array([np.sin(np.radians(thing.turn)), np.cos(np.radians(thing.turn))])
    inside = about(1, below.turn).T @ np.array([way[0], 0, way[1]])
    to_edge = min(below.size[n] / 2 / max(abs(inside[n]), 1e-6) for n in (0, 2))
    spot = middle + way * max(to_edge - leg_room(figure_of(thing)), 0)
    return round(float(spot[0]), 3), round(float(spot[1]), 3)


def _with(stage: Stage, thing: Thing) -> Stage:
    return replace(stage, things=tuple(thing if one.name == thing.name else one for one in stage.things))


def skins(stage: Stage) -> list[tuple[str, np.ndarray, np.ndarray, np.ndarray]]:
    """Name, points, looks and faces of everything, as it stands."""
    from .drawing import smooth

    made = []
    for name, one in placed(stage).items():
        if one.figure:
            points = one.out(one.figure.points)
            made.append((name, points, smooth(points, one.figure.faces), one.figure.faces))
        else:
            points, faces, looks = skin(one.thing.shape, one.thing.size, one.thing.window, one.thing.of)
            made.append((name, one.out(points), looks @ one.frame.T, faces))
    return made


__all__ = ["Placed", "boxes", "figure_of", "hold", "look", "placed", "skins", "wished"]
