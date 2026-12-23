"""How things stand, in plain English: which way large ones run, and what lies on what. A model that only hears "stairs" turns them towards us."""
from __future__ import annotations

import re

import numpy as np

from .aiming import looks_from, view, zoom
from .scene import Stage, Thing
from .setting import Placed, placed

_PLAIN = {"box", "block", "ball", "column", "cylinder", "wall", "table", "stairs", "steps", "step", "figure", "person", "thing", "solid", "man", "woman", "girl", "boy", "one", "her", "him", "she", "he", "me", "you", "someone", "somebody", "left one", "right one"}
_LARGE, _LONG, _WIDE = 1.2, 1.5, 0.25
_MOST = 5


def things_in_words(stage: Stage, shares: dict[str, float]) -> str:
    """Sentences about everything that has a direction or carries something. `shares` says how much of the picture each thing takes; what is hardly seen is not told."""
    standing = placed(stage)
    seen = {name: one for name, one in standing.items() if shares.get(name, 0) > 0.0004}
    carried = {one.thing.on.casefold(): one for one in seen.values() if one.thing.on}
    nouns = {name: _noun(one.thing, carried.get(name.casefold())) for name, one in seen.items()}
    alone = {build: sum(one.thing.person and one.thing.build == build for one in standing.values()) == 1 for build in ("woman", "man")}
    lines, told = [], set()
    for name in sorted(seen, key=lambda name: -shares[name]):
        one, noun = seen[name], nouns[name]
        how = "" if one.figure or not noun else _wall(stage, one) if one.thing.shape == "wall" else _how(stage, one, standing)
        if how:
            if _many(noun) and one.thing.shape != "stairs":
                how = re.sub(r"^(stand|hang|run|close)s", r"\1", how)
            lines.append(f"{_first(noun, noun in name)}{_where(stage, one)} {how}")
            told.add(name)
    for name, one in seen.items():
        under = next((other for other in seen if other.casefold() == one.thing.on.casefold()), "") if one.thing.on else ""
        if not under:
            continue
        noun, on = nouns[name], nouns[under] or "a box"
        does = "sit" if one.figure and one.thing.rests == "seat" else "stand"
        lines.append(f"{_first(noun, bool(one.figure) and (noun in name or alone[one.thing.build]) or _many(noun), 'one single')} {does}{'' if _many(noun) else 's'} on {_again(on) if under in told or nouns[under] else on}")
        told.add(under)
    return " ".join(f"{line[0].upper()}{line[1:]}." for line in lines[:_MOST])


def _how(stage: Stage, one: Placed, standing: dict[str, Placed]) -> str:
    wide, high, deep = one.thing.size
    lifted = one.foot[1] > 0.4 and not one.thing.on
    if one.thing.shape == "stairs":
        return _stairs(stage, one)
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


def _stairs(stage: Stage, one: Placed) -> str:
    wide, high, deep = one.thing.size
    foot, top = _spots(stage, one.out(np.array([[0, 0, deep / 2], [0, high, -deep / 2]])))
    turned = _turned(stage, one)
    if abs(turned) < 14:
        return "faces us, its steps straight across the picture"
    if abs(turned) > 150:
        return "is seen from behind, its high back towards us"
    if abs(turned) > 110:
        return f"is seen from behind at an angle, its high end nearer to us, coming down towards the {'left' if turned < 0 else 'right'}"
    to = "right" if top[0] > foot[0] else "left"
    side = "right" if turned < 0 else "left"
    if 70 < abs(turned) < 110:
        return f"is seen from the side, rising to the {to}"
    rises = f"rising from the {'lower ' if top[1] < foot[1] else 'upper '}{'left' if to == 'right' else 'right'} to the {'upper' if top[1] < foot[1] else 'lower'} {to}"
    return f"stands at an angle, {rises}, its bare side wall facing the {side} edge"


def _where(stage: Stage, one: Placed) -> str:
    middle = _spots(stage, one.middle[None])[0][0]
    return "" if one.thing.shape == "wall" or 0.3 < middle < 0.7 else f" on the {'left' if middle < 0.5 else 'right'}"


def _wall(stage: Stage, one: Placed) -> str:
    opening = one.thing.window
    has = "" if not opening else ", with an open doorway in it" if opening[2] < 0.1 else ", with one window in it"
    turned = (one.thing.turn - looks_from(stage.camera) + 90) % 180 - 90
    middle = _spots(stage, one.middle[None])[0]
    if abs(turned) < 50:
        return f"closes the picture at the back{has}"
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


def _noun(thing: Thing, on_it: Placed | None) -> str:
    """What somebody called it, if that is an English word of its own. Else what its shape and measures make of it, or nothing."""
    name = re.sub(r"\s*\d+$", "", thing.name).strip()
    wide, high, deep = thing.size
    long = max(wide, deep)
    if re.fullmatch(r"[A-Za-z][A-Za-z' -]*", name) and name.casefold() not in _PLAIN and not (thing.person and name.endswith("ing")):
        return f"long narrow {name}" if name.casefold() == "shelf" and long > _LONG * min(wide, deep) else name
    if thing.person:
        return "girl" if thing.build == "woman" else "boy"
    if thing.shape == "box":
        if thing.up > 0.4 and high < 0.15:
            return "long narrow shelf" if long > _LONG * min(wide, deep) else "shelf"
        if on_it is not None and on_it.figure and on_it.thing.rests == "seat":
            return "long bench" if long > _LARGE else "box"
        return "long counter" if 0.75 <= high <= 1.3 and long > _LARGE and long > _LONG * min(wide, deep) else ""
    return {"stairs": "short flight of steps", "table": "table", "wall": "plain wall", "solid": ""}.get(thing.shape, "thing" if thing.on else "")


def _first(noun: str, known: bool, one: str = "one") -> str:
    return noun if noun[0].isupper() else f"the {noun}" if known else f"{one} {noun}"


def _again(noun: str) -> str:
    return noun if noun[0].isupper() else f"the {noun.split()[-1] if noun.startswith(('long ', 'short ')) else noun}"


def _many(noun: str) -> bool:
    return noun[0].islower() and noun.endswith("s") and not noun.endswith("ss") and noun != "short flight of steps"
