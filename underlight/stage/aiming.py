"""The camera and the lamp in the words of somebody who takes photographs: from where, how near, over whose shoulder."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np

from ..hub import Trouble
from .scene import FILM, LENS, REACH, SHAPES, Camera, Lamp, Stage, direction, number, numbers, _only
from .setting import Placed, placed, skins
from .shapes import boxes
from .words import DIRECTIONS

SHOWS = {"face": (0.93, 0.26), "half": (0.74, 0.62), "knees": (0.62, 0.86), "whole": (0.5, 1.12)}
"""Where one looks and how much of a person's height the picture takes in."""
_FULL = 0.94


def view(camera: Camera) -> tuple[np.ndarray, np.ndarray]:
    """Where the camera is, and its right, up and ahead as rows."""
    eye = np.array([camera.at[0], camera.height, camera.at[1]], float)
    ahead = np.array(camera.looks_at, float) - eye
    ahead = ahead / (np.linalg.norm(ahead) or 1)
    if abs(ahead[1]) > 0.999:
        ahead = np.array([0, ahead[1], -0.045])
        ahead = ahead / np.linalg.norm(ahead)
    right = np.cross(ahead, (0, 1, 0))
    right = right / np.linalg.norm(right)
    return eye, np.stack([right, np.cross(right, ahead), ahead])


def zoom(stage: Stage) -> float:
    """The long side of the picture is the long side of the film, whichever way the camera is held."""
    return stage.camera.lens / FILM * max(stage.size)


def looks_from(camera: Camera) -> float:
    """The turn from what is looked at towards the camera."""
    return float(np.degrees(np.arctan2(camera.at[0] - camera.looks_at[0], camera.at[1] - camera.looks_at[2])))


def around_camera(stage: Stage) -> list[str]:
    """What the camera stands inside, and would see nothing but. It is left out of the pictures, unless something else is in there too: then it is a room."""
    eye, standing = view(stage.camera)[0], placed(stage)
    return [name for name, one in standing.items() if not one.figure and _within(one, eye, 0.08) and not any(_within(one, other.middle, -0.02) for other in standing.values() if other is not one)]


def _within(one: Placed, place: np.ndarray, beyond: float) -> bool:
    x, y, z = one.back(place)
    return one.thing.shape in SHAPES and any(abs(x - box[0]) < box[3] / 2 + beyond and -beyond < y - box[1] < box[4] + beyond and abs(z - box[2]) < box[5] / 2 + beyond for box in boxes(one.thing.shape, one.thing.size, one.thing.window))


def camera(given: Any, stage: Stage) -> Camera:
    if not isinstance(given, dict):
        raise Trouble("stage_not_read", where="camera", given=str(given)[:80])
    _only(given, ("at", "height", "lens", "looks_at", "from", "distance", "behind", "shows"), "camera")
    now = stage.camera
    if "lens" in given:
        now = replace(now, lens=number(given["lens"], "camera.lens", *LENS))
    standing = placed(stage)
    if "behind" in given:
        now = _behind(now, standing[stage.thing(str(given["behind"])).name], given, standing)
    shows = str(given.get("shows", ""))
    if shows and shows not in (*SHOWS, "everything"):
        raise Trouble("not_a_choice", argument="camera.shows", given=shows, choices=", ".join([*SHOWS, "everything"]))
    who = None
    if "looks_at" in given:
        if isinstance(given["looks_at"], (list, tuple)):
            place = given["looks_at"]
            now = replace(now, looks_at=numbers([place[0], 1.0, place[1]] if len(place) == 2 else place, "camera.looks_at", 3))
        else:
            who = standing[stage.thing(str(given["looks_at"])).name]
            now = replace(now, looks_at=_aim(who, shows or "half"))
    elif shows in SHOWS and "behind" not in given:
        who = min((one for one in standing.values() if one.figure), key=lambda one: float(np.linalg.norm(one.middle - np.array(now.looks_at))), default=None)
        now = replace(now, looks_at=_aim(who, shows)) if who else now
    if "height" in given:
        now = replace(now, height=number(given["height"], "camera.height", 0.02, REACH))
    if "at" in given:
        now = replace(now, at=numbers(given["at"], "camera.at", 2))
    elif "behind" not in given and ({"from", "distance", "shows"} & set(given)):
        turn = _from_where(given["from"], "camera.from") if "from" in given else looks_from(now)
        way = np.array([np.sin(np.radians(turn)), np.cos(np.radians(turn))])
        if "distance" in given:
            far = number(given["distance"], "camera.distance", 0.2, REACH)
        elif who and who.figure and shows != "everything":
            far = SHOWS[shows or "whole"][1] * who.thing.height * zoom(replace(stage, camera=now)) / stage.size[1]
        else:
            return _all_in(replace(stage, camera=now), way, "looks_at" in given)
        now = replace(now, at=(round(now.looks_at[0] + way[0] * far, 3), round(now.looks_at[2] + way[1] * far, 3)))
    return now


def _aim(one: Placed, shows: str) -> tuple[float, float, float]:
    x, y, z = one.middle
    if one.figure:
        points = one.out(one.figure.points)
        x, low, z = (points.min(0) + points.max(0)) / 2 * (1, 0, 1) + (0, points[:, 1].min(), 0)
        y = low + (one.top - low) * SHOWS.get(shows, SHOWS["whole"])[0]
    return round(float(x), 3), round(float(y), 3), round(float(z), 3)


def _behind(now: Camera, who: Placed, given: dict[str, Any], standing: dict[str, Placed]) -> Camera:
    """Over somebody's shoulder, towards whom they face."""
    ahead = who.frame @ np.array([0, 0, 1.0])
    others = [one for one in standing.values() if one is not who and one.figure and (one.middle - who.middle) @ ahead > 0.2]
    seen = min(others, key=lambda one: float(np.linalg.norm(one.middle - who.middle)), default=None)
    towards = np.array(_aim(seen, "half")) if seen else who.middle + ahead * 3
    way = towards - who.middle
    way[1] = 0
    way /= np.linalg.norm(way) or 1
    far = number(given.get("distance", 0.75), "camera.behind.distance", 0.2, REACH)
    aside = np.cross(way, (0, 1, 0)) * (0.16 + 0.42 * far)
    eye = who.middle - way * far + aside
    shoulder = who.joint("neck")[1] if who.figure else who.top
    return replace(now, at=(round(float(eye[0]), 3), round(float(eye[2]), 3)), height=round(float(shoulder) + 0.12, 3), looks_at=tuple(round(float(v), 3) for v in towards - aside * 0.25))


def _all_in(stage: Stage, way: np.ndarray, aimed: bool) -> Camera:
    """As near as it can be with everything in the picture. Walls and floors may be cut."""
    points = [points for (_, points, _, _), thing in zip(skins(stage), stage.things) if thing.shape != "wall"] or [points for _, points, _, _ in skins(stage)]
    if not points:
        return replace(stage.camera, at=(round(float(way[0]) * 4, 3), round(float(way[1]) * 4, 3)))
    cloud = np.concatenate(points)
    now = stage.camera
    if not aimed:
        now = replace(now, looks_at=tuple(round(float(v), 3) for v in (cloud.min(0) + cloud.max(0)) / 2))
    half = np.array(stage.size) / 2 / zoom(stage) * _FULL
    near, far = 0.3, REACH
    for _ in range(24):
        middle = (near + far) / 2
        eye, frame = view(replace(now, at=(now.looks_at[0] + way[0] * middle, now.looks_at[2] + way[1] * middle)))
        ahead = (cloud - eye) @ frame.T
        fits = (ahead[:, 2] > 0.1).all() and (np.abs(ahead[:, :2]) <= ahead[:, 2:] * half).all()
        near, far = (near, middle) if fits else (middle, far)
    return replace(now, at=(round(float(now.looks_at[0] + way[0] * far), 3), round(float(now.looks_at[2] + way[1] * far), 3)))


def lamp(given: Any, stage: Stage) -> Lamp:
    if not isinstance(given, dict):
        raise Trouble("stage_not_read", where="lamp", given=str(given)[:80])
    _only(given, ("comes_from", "height", "strength"), "lamp")
    now = stage.lamp
    if "comes_from" in given:
        now = replace(now, comes_from=_seen_from_camera(given["comes_from"], stage))
    if "height" in given:
        now = replace(now, height=number(given["height"], "lamp.height", 2, 89))
    if "strength" in given:
        now = replace(now, strength=number(given["strength"], "lamp.strength", 0, 1))
    return now


def _seen_from_camera(given: Any, stage: Stage) -> float:
    """In words it is meant as one sees the picture; a number is a turn on the stage."""
    turn = direction(given, "lamp.comes_from")
    if isinstance(given, str) and given.strip().casefold() in DIRECTIONS:
        turn = (turn + looks_from(stage.camera) + 180) % 360 - 180
    return round(turn, 1)


def _from_where(given: Any, where: str) -> float:
    return direction(given, where)


__all__ = ["SHAPES", "SHOWS", "around_camera", "camera", "lamp", "looks_from", "view", "zoom"]
