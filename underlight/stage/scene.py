"""The stage as it is written down: plain JSON in metres and degrees, read and made whole here and nowhere else.

x goes to the right, z comes towards where one stands at first, y is up. A turn of 0 looks along z, 90 along x. `README.md` lists every word.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..hub import Trouble, near
from .solids import solids
from .words import DIRECTIONS

FORMAT = 1
FILM = 36.0
SHAPES = {"box": (0.6, 0.6, 0.6), "ball": (0.4, 0.4, 0.4), "cylinder": (0.4, 0.8, 0.4), "wall": (3.0, 2.6, 0.12), "table": (1.4, 0.74, 0.8), "stairs": (1.2, 1.08, 1.8)}
SIDES = (256, 2048)
LENS = (12.0, 200.0)
MOST = 40
REACH = 40.0

Three = tuple[float, float, float]


@dataclass(frozen=True)
class Thing:
    name: str
    shape: str
    at: tuple[float, float] = (0.0, 0.0)
    turn: float = 0.0
    on: str = ""
    up: float = 0.0
    size: Three = (0.0, 0.0, 0.0)
    window: Three | None = None
    of: str = ""
    """The file of a solid thing, below ComfyUI's output folder."""
    build: str = "woman"
    height: float = 1.7
    pose: str = "at_ease"
    joints: dict[str, list[float]] = field(default_factory=dict)

    @property
    def person(self) -> bool:
        return self.shape == "figure"

    @property
    def turns(self) -> dict[str, list[float]]:
        return {**poses()[self.pose]["joints"], **self.joints}

    @property
    def rests(self) -> str:
        return poses()[self.pose].get("rests", "feet")


@dataclass(frozen=True)
class Camera:
    at: tuple[float, float] = (0.0, 4.2)
    height: float = 1.4
    lens: float = 35.0
    looks_at: Three = (0.0, 0.95, 0.0)


@dataclass(frozen=True)
class Lamp:
    """`comes_from` is a turn like any other, `height` how many degrees it stands above the floor."""

    comes_from: float = -50.0
    height: float = 40.0
    strength: float = 0.75


@dataclass(frozen=True)
class Stage:
    size: tuple[int, int] = (1216, 832)
    camera: Camera = Camera()
    lamp: Lamp = Lamp()
    things: tuple[Thing, ...] = ()
    held: tuple[str, ...] = ()
    """What the person set with their own hands: names of things, `camera.lens`, `lamp.comes_from`, `size`. An AI leaves those alone."""

    def thing(self, name: str) -> Thing:
        for thing in self.things:
            if thing.name.casefold() == str(name).casefold():
                return thing
        raise Trouble("stage_no_such_thing", given=str(name), nearest=", ".join(near(str(name), [thing.name for thing in self.things])) or "-")

    def told(self) -> dict[str, Any]:
        return {"format": FORMAT, "size": list(self.size), "camera": {"at": _short(self.camera.at), "height": _short(self.camera.height), "lens": _short(self.camera.lens), "looks_at": _short(self.camera.looks_at)},
                "lamp": {"comes_from": _short(self.lamp.comes_from), "height": _short(self.lamp.height), "strength": _short(self.lamp.strength)}, "things": [_told(thing) for thing in self.things], **({"held": list(self.held)} if self.held else {})}


@lru_cache(maxsize=None)
def poses() -> dict[str, Any]:
    return json.loads(Path(__file__).with_name("poses.json").read_text(encoding="utf-8"))["poses"]


@lru_cache(maxsize=None)
def pairs() -> dict[str, Any]:
    return json.loads(Path(__file__).with_name("poses.json").read_text(encoding="utf-8"))["pairs"]


def read(given: Any, before: Stage | None = None) -> Stage:
    """What somebody gave, laid over the stage as it was. Things are known by their names; what is not named stays."""
    if isinstance(given, str):
        try:
            given = json.loads(given)
        except ValueError:
            raise Trouble("stage_not_read", where="stage", given=given[:80]) from None
    if not isinstance(given, dict):
        raise Trouble("stage_not_read", where="stage", given=str(given)[:80])
    if int(given.get("format", FORMAT)) > FORMAT:
        raise Trouble("stage_newer", given=given["format"], known=FORMAT)
    _only(given, ("format", "size", "camera", "lamp", "things", "take_away", "held"), "stage")
    stage = before or Stage()
    if "size" in given:
        stage = replace(stage, size=_picture(given["size"]))
    gone = {str(name).casefold() for name in given.get("take_away", [])}
    things = {thing.name.casefold(): thing for thing in stage.things if thing.name.casefold() not in gone}
    wishes: list[tuple[str, dict[str, Any]]] = []
    for one in _listed(given.get("things", [])):
        name, thing, wish = _thing(one, things)
        things[name.casefold()] = thing
        wishes.append((name, wish))
    if len(things) > MOST:
        raise Trouble("stage_too_full", count=len(things), most=MOST)
    from . import aiming, setting

    stage = replace(stage, things=tuple(things.values()))
    stage = setting.wished(stage, wishes)
    if "camera" in given:
        stage = replace(stage, camera=aiming.camera(given["camera"], stage))
    if "lamp" in given:
        stage = replace(stage, lamp=aiming.lamp(given["lamp"], stage))
    if "held" in given:
        stage = replace(stage, held=tuple(dict.fromkeys(str(name) for name in given["held"])))
    return stage


def of(stage: Stage, name: str) -> Any:
    """What a name of `held` stands for on this stage, to see whether it was changed."""
    part, _, word = name.partition(".")
    if name == "size" or part in ("camera", "lamp") and word:
        return stage.size if name == "size" else getattr(getattr(stage, part), word, None)
    return next((_told(thing) for thing in stage.things if thing.name.casefold() == name.casefold()), None)


def number(value: Any, where: str, low: float, high: float) -> float:
    try:
        found = float(str(value).removesuffix("mm").removesuffix("m").strip()) if isinstance(value, str) else float(value)
    except (TypeError, ValueError):
        raise Trouble("stage_not_read", where=where, given=str(value)[:80]) from None
    if not math.isfinite(found):
        raise Trouble("stage_not_read", where=where, given=str(value)[:80])
    return min(max(found, low), high)


def numbers(value: Any, where: str, count: int, low: float = -REACH, high: float = REACH) -> tuple[float, ...]:
    if not isinstance(value, (list, tuple)) or len(value) != count:
        raise Trouble("stage_not_read", where=where, given=str(value)[:80])
    return tuple(number(one, where, low, high) for one in value)


def direction(value: Any, where: str) -> float:
    if isinstance(value, str) and value.strip().casefold() in DIRECTIONS:
        return DIRECTIONS[value.strip().casefold()]
    turn = number(value, where, -3600, 3600)
    return 180 - (180 - turn) % 360


def _picture(value: Any) -> tuple[int, int]:
    """Whole steps of 16, because that is what the models draw."""
    wide, high = numbers(value, "size", 2, *SIDES)
    return round(wide / 16) * 16, round(high / 16) * 16


_PLAIN = ("name", "shape", "at", "turn", "on", "up", "size", "window", "of", "build", "height", "pose", "joints")
_WISHES = ("faces", "looks_at", "left_hand_on", "right_hand_on", "left_foot_on", "right_foot_on")
_PEOPLE = ("build", "height", "pose", "joints", *_WISHES[1:])


def _thing(given: Any, known: dict[str, Thing]) -> tuple[str, Thing, dict[str, Any]]:
    if not isinstance(given, dict):
        raise Trouble("stage_not_read", where="things", given=str(given)[:80])
    _only(given, (*_PLAIN, *_WISHES), "things")
    name = str(given.get("name") or _free(str(given.get("shape", "thing")), known))[:40]
    old = known.get(name.casefold())
    shape = str(given.get("shape") or (old.shape if old else ""))
    of = str(given.get("of") or (old.of if old else ""))
    shape = "solid" if of and not given.get("shape") else shape
    if shape not in (*SHAPES, "figure", "solid"):
        raise Trouble("not_a_choice", argument=f"{name}.shape", given=shape, choices=", ".join([*SHAPES, "figure", "solid"]))
    if none := [word for word in _PEOPLE if word in given and not (shape == "figure" or word == "pose" and shape == "solid")]:
        raise Trouble("stage_not_for_it", name=name, given=", ".join(none), works=", ".join(["at", "turn", "faces", "on", "up", "size", *(["pose"] if shape == "solid" else [])]))
    if shape == "solid":
        before = old if old and old.shape == "solid" else None
        file, size = solids.stands(of, given, (before.of, before.size) if before else None)
        thing = replace(before or Thing(name=name, shape=shape), of=file, size=size)
    else:
        thing = old if old and old.shape == shape else Thing(name=name, shape=shape, size=SHAPES.get(shape, (0, 0, 0)))
    if "at" in given:
        thing = replace(thing, at=numbers(given["at"], f"{name}.at", 2))
    if "turn" in given:
        thing = replace(thing, turn=direction(given["turn"], f"{name}.turn"))
    if "on" in given:
        thing = replace(thing, on="" if str(given["on"] or "").casefold() in ("", "floor", "ground") else str(given["on"]))
    if "up" in given:
        thing = replace(thing, up=number(given["up"], f"{name}.up", 0, 20))
    if thing.person:
        build, pose = str(given.get("build", thing.build)), str(given.get("pose", thing.pose)).strip().replace(" ", "_").replace("-", "_")
        if build not in ("woman", "man"):
            raise Trouble("not_a_choice", argument=f"{name}.build", given=build, choices="woman, man")
        if pose not in poses():
            raise Trouble("not_a_choice", argument=f"{name}.pose", given=pose, choices=", ".join(poses()))
        joints = {} if "pose" in given and pose != thing.pose else dict(thing.joints)
        thing = replace(thing, build=build, pose=pose, height=number(given.get("height", thing.height), f"{name}.height", 0.6, 2.4), joints={**joints, **_joints(given.get("joints", {}), name)})
    else:
        size = given.get("size", thing.size)
        size = thing.size if shape == "solid" and isinstance(size, (int, float)) else [size] * 3 if isinstance(size, (int, float)) else [*size, size[0]] if isinstance(size, (list, tuple)) and len(size) == 2 else size
        window = given.get("window", thing.window)
        thing = replace(thing, size=numbers(size, f"{name}.size", 3, 0.02, REACH), window=numbers(window, f"{name}.window", 3, 0, REACH) if window and shape == "wall" else None)
    return name, thing, {**{wish: given[wish] for wish in _WISHES if wish in given}, **({"settle": True} if "on" in given and "at" not in given and (not old or old.on != thing.on) else {})}


def _joints(given: Any, name: str) -> dict[str, list[float]]:
    from .figure import SIZES

    if not isinstance(given, dict):
        raise Trouble("stage_not_read", where=f"{name}.joints", given=str(given)[:80])
    found = {}
    for joint, turns in given.items():
        if joint not in SIZES:
            raise Trouble("not_a_choice", argument=f"{name}.joints", given=joint, choices=", ".join(SIZES))
        turns = turns if isinstance(turns, (list, tuple)) else [turns]
        turns = [*turns, 0, 0, 0][: SIZES[joint]]
        found[joint] = [round(number(turn, f"{name}.joints.{joint}", -200, 200), 1) for turn in turns]
    return found


def _free(shape: str, known: dict[str, Thing]) -> str:
    count = 1
    while f"{shape} {count}".casefold() in known:
        count += 1
    return f"{shape} {count}"


def _listed(given: Any) -> list[Any]:
    """Some AIs write the things as names with what they are."""
    return [{"name": name, **thing} for name, thing in given.items() if isinstance(thing, dict)] if isinstance(given, dict) else list(given or [])


def _only(given: dict[str, Any], known: tuple[str, ...], where: str) -> None:
    for name in given:
        if name not in known:
            raise Trouble("stage_unknown_word", where=where, given=name, nearest=", ".join(near(name, known)))


def _told(thing: Thing) -> dict[str, Any]:
    told: dict[str, Any] = {"name": thing.name, "shape": thing.shape, "at": _short(thing.at), "turn": _short(thing.turn)}
    if thing.on:
        told["on"] = thing.on
    if thing.up:
        told["up"] = _short(thing.up)
    if thing.person:
        return {**told, "build": thing.build, "height": _short(thing.height), "pose": thing.pose, **({"joints": thing.joints} if thing.joints else {})}
    return {**told, **({"of": thing.of} if thing.of else {}), **({"pose": pose} if thing.of and (pose := solids.pose_of(thing.of)[1]) else {}), "size": _short(thing.size), **({"window": _short(thing.window)} if thing.window else {})}


def _short(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        return [_short(one) for one in value]
    value = round(float(value), 3)
    return int(value) if value.is_integer() else value
