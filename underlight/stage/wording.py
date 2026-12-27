"""How things stand, in plain English: which way large ones run, and what lies on what. A model that only hears "stairs" turns them towards us."""
from __future__ import annotations

import re

import numpy as np

from .aiming import looks_from, view, zoom
from .scene import Stage, Thing
from .setting import Placed, placed

_PLAIN = {"box", "block", "ball", "column", "cylinder", "wall", "table", "stairs", "steps", "step", "figure", "person", "thing", "solid", "man", "woman", "girl", "boy", "one", "her", "him", "she", "he", "me", "you", "someone", "somebody", "left one", "right one"}
_LARGE, _LONG, _WIDE, _BENCH = 1.2, 1.5, 0.25, 2.6
_MOST = 5
_PEOPLE = {"man", "woman", "girl", "boy", "child", "baby"}
_NAME = r"[A-Za-z][A-Za-z' -]*"
_FLIGHT, _FEW = "flight of steps", "short flight of steps"
_SOME, _COUNT = "One of them", ("two", "three", "four", "several")


def things_in_words(stage: Stage, shares: dict[str, float]) -> str:
    """Sentences about everything that has a direction or carries something. `shares` says how much of the picture each thing takes; what is hardly seen is not told."""
    standing = placed(stage)
    seen = {name: one for name, one in standing.items() if shares.get(name, 0) > 0.0004}
    carried = {one.thing.on.casefold(): one for one in seen.values() if one.thing.on}
    builds = [one.thing.build for one in standing.values() if one.thing.person]
    nouns = {name: _somebody(one.thing, builds) if one.figure else _noun(one.thing, carried.get(name.casefold()), _before_a_wall(one, standing)) for name, one in seen.items()}
    often = [*nouns.values()]
    clear = all(one.figure or one.thing.shape == "wall" or one.thing.on or one.foot[1] > 0.4 for one in standing.values())
    lines = []
    for name in sorted(seen, key=lambda name: -shares[name]):
        one, noun = seen[name], nouns[name]
        how = "" if one.figure or not noun else _wall(stage, one, clear) if one.thing.shape == "wall" else _how(stage, one, standing)
        if how:
            if _many(noun):
                how = re.sub(r"^(stand|hang|run|close|rise|face|come)s", r"\1", re.sub(r"^is ", "are ", how)).replace(" its ", " their ")
            lines.append(f"{_called(noun, often)}{_where(stage, one)} {how}")
    lying: dict[tuple[str, str, str], int] = {}
    for name, one in seen.items():
        under = next((other for other in seen if other.casefold() == one.thing.on.casefold()), "") if one.thing.on else ""
        noun = nouns[name]
        if under and not noun and nouns[under] == "shelf" and sum(other.thing.on.casefold() == under.casefold() for other in seen.values()) == 1:
            lines.append("There is only one thing on the shelf")
        if not under or not noun or not nouns[under]:
            continue
        does = "sit" if one.figure and one.thing.rests == "seat" else "stand"
        what = noun, does, _called("steps" if nouns[under] in (_FLIGHT, _FEW) else nouns[under], often)
        lying[what] = lying.get(what, 0) + 1
    for (noun, does, on), count in lying.items():
        if count == 1:
            lines.append(f"{_called(noun, often)} {does}{'' if _many(noun) else 's'} on {on}")
        else:
            lines.append(f"{_COUNT[min(count, 5) - 2]} {'of them' if noun == _SOME else noun if _many(noun) else noun + 's'} {does} on {on}")
    return " ".join(f"{line[0].upper()}{line[1:]}." for line in lines[:_MOST])


def _how(stage: Stage, one: Placed, standing: dict[str, Placed]) -> str:
    wide, high, deep = one.thing.size
    lifted = one.foot[1] > 0.4 and not one.thing.on
    if one.thing.shape == "stairs":
        return _stairs(stage, one, any(other.thing.shape == "wall" for other in standing.values()))
    if one.thing.shape not in ("box", "table") or not (lifted and high < 0.15) and (max(wide, deep) < _LARGE or max(wide, deep) < _LONG * min(wide, deep)):
        return ""
    place = f"hangs {'high up ' if one.foot[1] > 1.2 else ''}{'on the wall' if _before_a_wall(one, standing) else 'above the ground'}" if lifted and high < 0.15 else "stands"
    way = _way(stage, one, (0.5, 0) if wide >= deep else (0, 0.5))
    return f"{place}{',' if place != 'stands' and way else ''} {way}".strip() if way or place != "stands" else ""


def _way(stage: Stage, one: Placed, half: tuple[float, float]) -> str:
    """How the long side of something lies in the picture."""
    wide, high, deep = one.thing.size
    ends = _spots(stage, one.out(np.array([[-half[0] * wide, high, -half[1] * deep], [half[0] * wide, high, half[1] * deep]])))
    (x, _, near), (x2, _, far) = sorted(ends, key=lambda spot: spot[0])
    length, across = max(wide, deep), x2 - x
    if across < _WIDE and abs(near - far) < 0.7 * length:
        return ""
    if abs(near - far) > 0.85 * length:
        return "with its narrow end towards us, leading away into the picture"
    if abs(near - far) < 0.26 * length:
        return "straight across the picture"
    return f"at an angle, its {'left' if near < far else 'right'} end nearer to us"


def _stairs(stage: Stage, one: Placed, indoors: bool) -> str:
    wide, high, deep = one.thing.size
    foot, top = _spots(stage, one.out(np.array([[0, 0, deep / 2], [0, high, -deep / 2]])))
    turned = _turned(stage, one)
    if abs(turned) < 14:
        return "faces us, straight across the picture"
    if abs(turned) > 150:
        return "is seen from behind, its high back towards us"
    if abs(turned) > 110:
        return f"is seen from behind at an angle, its high end nearer to us, coming down towards the {'left' if turned < 0 else 'right'}"
    to = "right" if top[0] > foot[0] else "left"
    if 70 < abs(turned) < 110:
        return f"is seen from the side, rising to the {to}"
    rises = f"rising from the {'lower ' if top[1] < foot[1] else 'upper '}{'left' if to == 'right' else 'right'} to the {'upper' if top[1] < foot[1] else 'lower'} {to}"
    return f"stands at an angle, {rises}" if indoors else f"stands free on open ground, {rises}, nothing beside it"


def _where(stage: Stage, one: Placed) -> str:
    middle = _spots(stage, one.middle[None])[0][0]
    return "" if one.thing.shape == "wall" or 0.3 < middle < 0.7 else f" on the {'left' if middle < 0.5 else 'right'}"


def _wall(stage: Stage, one: Placed, clear: bool) -> str:
    opening = one.thing.window
    has = "" if not opening else ", with an open doorway in it" if opening[2] < 0.1 else ", with one window in it"
    turned = (one.thing.turn - looks_from(stage.camera) + 90) % 180 - 90
    middle = _spots(stage, one.middle[None])[0]
    if abs(turned) < 50:
        return f"{'' if 'back' in one.thing.name.casefold() else 'at the back '}is bare{has}{', the floor before it is empty' if clear else ''}"
    return f"runs along the {'left' if middle[0] < 0.5 else 'right'} side{has}"


def _turned(stage: Stage, one: Placed) -> float:
    """The turn from the way to the camera to where its front looks, -180 to 180."""
    eye, _ = view(stage.camera)
    to = eye - one.middle
    return float((one.thing.turn - np.degrees(np.arctan2(to[0], to[2])) + 180) % 360 - 180)


def _spots(stage: Stage, points: np.ndarray) -> np.ndarray:
    """Shares of the picture from the left and from the top, and metres ahead. What lies behind the camera counts as just before it."""
    eye, frame = view(stage.camera)
    ahead = (points - eye) @ frame.T
    far = np.maximum(ahead[:, 2], 0.1)
    return np.stack([0.5 + ahead[:, 0] / far * zoom(stage) / stage.size[0], 0.5 - ahead[:, 1] / far * zoom(stage) / stage.size[1], ahead[:, 2]], 1)


def _before_a_wall(one: Placed, standing: dict[str, Placed]) -> bool:
    for wall in standing.values():
        if wall.thing.shape == "wall":
            x, _, z = wall.back(one.middle)
            if abs(x) < wall.thing.size[0] / 2 and abs(z) < max(one.thing.size[0], one.thing.size[2]) / 2 + 0.3:
                return True
    return False


def _somebody(thing: Thing, builds: list[str]) -> str:
    """A name of their own, or she and he: whether it is a girl or an old woman, only the person has said."""
    name = re.sub(r"\s*\d+$", "", thing.name).strip()
    if name.casefold() in _PEOPLE or re.fullmatch(_NAME, name) and name.casefold() not in _PLAIN and not name.endswith("ing"):
        return name
    return _SOME if builds.count(thing.build) > 1 else "She" if thing.build == "woman" else "He"


def _noun(thing: Thing, on_it: Placed | None, by_a_wall: bool) -> str:
    """What somebody called it, if that is an English word of its own. Else what its shape and measures make of it, or nothing."""
    name = re.sub(r"\s*\d+$", "", thing.name).strip()
    wide, high, deep = thing.size
    long = max(wide, deep)
    if re.fullmatch(_NAME, name) and name.casefold() not in _PLAIN:
        return name
    if thing.shape == "box":
        if thing.up > 0.4 and high < 0.15:
            return "shelf" if by_a_wall else ""
        if on_it is not None and on_it.figure and on_it.thing.rests == "seat":
            return "low wall" if long > _BENCH else "long bench" if long > _LARGE else ""
        return "long counter" if 0.75 <= high <= 1.3 and long > _LARGE and long > _LONG * min(wide, deep) else ""
    return {"stairs": _FEW if high < 2.6 else _FLIGHT, "table": "table", "wall": "wall"}.get(thing.shape, "")


def _called(noun: str, often: list[str]) -> str:
    """The person has named most things already: "one jar" beside theirs is drawn as a second jar."""
    return noun if noun[0].isupper() else f"{'the' if often.count(noun) < 2 or _many(noun) else 'one'} {noun}"


def _many(noun: str) -> bool:
    return noun[0].islower() and noun.endswith("s") and not noun.endswith("ss") and noun not in (_FLIGHT, _FEW)
