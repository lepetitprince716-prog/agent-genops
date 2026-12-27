"""The pictures a stage gives: grey with its light, how far everything is, the skeletons, one colour for every thing."""
from __future__ import annotations

import colorsys
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np

from .aiming import around_camera, view, zoom
from .drawing import Seen, seen
from .scene import Stage
from .setting import placed, skins
from .solids import solids

FLOOR = 200
FAR = 60.0
_SHADOWS = 1400
_BONES = ((1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13), (1, 0), (0, 14), (14, 16), (0, 15), (15, 17))
_COLOURS = ((255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85))


@dataclass(frozen=True)
class Drawn:
    """The stage as the camera sees it, once. `whose` counts the things from 0; `FLOOR` is the floor, -1 is nothing."""

    stage: Stage
    seen: Seen
    lit: np.ndarray


@lru_cache(maxsize=4)
def _drawn(stage_text: str) -> Drawn:
    from .scene import read

    return _draw(read(stage_text))


def drawn(stage: Stage) -> Drawn:
    import json

    return _drawn(json.dumps(stage.told()))


def _draw(stage: Stage) -> Drawn:
    width, height = stage.size
    eye, frame = view(stage.camera)
    points, looks, faces, whose = _all(stage)
    found = seen((points - eye) @ frame.T, looks, faces, whose, width, height, zoom(stage))
    ways = _ways(width, height, zoom(stage)) @ frame
    near, owner, direction = _floor(found, ways, eye)
    place = eye + ways / np.maximum(near, 1e-6)[..., None]
    facing = np.where(((direction * ways).sum(-1) > 0)[..., None] & (owner != FLOOR)[..., None], -direction, direction)
    lit = _light(stage, points, faces, whose, place, facing, owner, near, np.clip(-(facing * ways).sum(-1) / np.linalg.norm(ways, axis=-1), 0, 1))
    return Drawn(stage, Seen(near, owner, facing), lit)


def _all(stage: Stage) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    points, looks, faces, whose, count = [np.zeros((0, 3))], [np.zeros((0, 3))], [np.zeros((0, 3), int)], [np.zeros(0, int)], 0
    unseen = around_camera(stage)
    for number, (name, own, own_looks, own_faces) in enumerate(skins(stage)):
        if name in unseen:
            continue
        points.append(own)
        looks.append(own_looks)
        faces.append(own_faces + count)
        whose.append(np.full(len(own_faces), number))
        count += len(own)
    return np.concatenate(points), np.concatenate(looks), np.concatenate(faces), np.concatenate(whose)


def _ways(width: int, height: int, zoomed: float) -> np.ndarray:
    x, y = np.meshgrid((np.arange(width) - width / 2 + 0.5) / zoomed, (height / 2 - 0.5 - np.arange(height)) / zoomed)
    return np.stack([x, y, np.ones_like(x)], -1)


def _floor(found: Seen, ways: np.ndarray, eye: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """`ways` go one metre ahead, so what is one divided by the distance is so for the floor too."""
    down = np.where(ways[..., 1] < -1e-6, -ways[..., 1] / max(eye[1], 1e-3), 0)
    down = np.where(down > 1 / FAR, down, 0)
    floor = down > found.near
    near, owner = np.where(floor, down, found.near), np.where(floor, FLOOR, found.whose)
    return near, owner, np.where(floor[..., None], np.array([0, 1.0, 0]), found.looks)


def lamp_way(stage: Stage) -> np.ndarray:
    turn, height = np.radians(stage.lamp.comes_from), np.radians(stage.lamp.height)
    return np.array([np.sin(turn) * np.cos(height), np.sin(height), np.cos(turn) * np.cos(height)])


def _light(stage: Stage, points: np.ndarray, faces: np.ndarray, whose: np.ndarray, place: np.ndarray, looks: np.ndarray, owner: np.ndarray, near: np.ndarray, to_us: np.ndarray, colour: np.ndarray | None = None) -> np.ndarray:
    """`colour` is what a full lamp would show, three values from 0 to 1 for every point. Without it everything is grey."""
    way = lamp_way(stage)
    strong = stage.lamp.strength
    turned = np.clip((looks * way).sum(-1), 0, 1)
    open_sky = _unshadowed(points, faces, whose, place, looks, way) if len(points) else 1.0
    from_above = 0.5 + 0.5 * looks[..., 1]
    ground = 0.2 + 0.16 * (1 - strong)
    light = ground * (0.55 + 0.75 * from_above) + (0.35 + 0.65 * strong) * turned * open_sky
    # a little light from where one stands, so that near and far tell apart in the shade
    light = light + 0.3 * to_us / (1 + (1 / np.maximum(near, 1e-3) / 2.2) ** 2) * (owner != FLOOR)
    ground, light = np.where(owner == FLOOR, 0.62, 0.8), np.where(np.isfinite(light), light, 0)
    lit = np.clip(light * ground, 0, 1) ** (1 / 1.6)
    ahead = np.where(near > 0, 1 / np.maximum(near, 1e-6), np.inf)
    air = np.exp(-np.maximum(ahead - 8, 0) / 22)
    sky = 0.5 + 0.12 * strong
    grey = np.where(owner == -1, sky, lit * air + sky * (1 - air)).astype(np.float32)
    if colour is None:
        return grey
    dyed = np.isfinite(colour).all(-1, keepdims=True)
    shown = np.clip(light[..., None] * np.where(dyed, colour, 0) ** 1.6, 0, 1) ** (1 / 1.6)
    return np.where(dyed, shown * air[..., None] + sky * (1 - air[..., None]), grey[..., None]).astype(np.float32)


def _unshadowed(points: np.ndarray, faces: np.ndarray, whose: np.ndarray, place: np.ndarray, looks: np.ndarray, way: np.ndarray) -> np.ndarray:
    """How much of the lamp reaches each place. The lamp is as far away as the sun, so one picture from its side tells."""
    right = np.cross((0, 1, 0), way)
    right /= np.linalg.norm(right) or 1
    frame = np.stack([right, np.cross(way, right), way])
    turned = points @ frame.T
    low, high = turned.min(0), turned.max(0)
    middle, reach = (low + high) / 2, max((high - low)[:2].max() / 2 * 1.03, 0.5)
    scale = _SHADOWS / 2 / reach
    from_lamp = (turned - middle) * (1, 1, -1)
    shade = -seen(from_lamp, turned, faces, whose, _SHADOWS, _SHADOWS, scale, flat=True).near
    blur = max(0.018 * scale, 0.8)
    # further off the skin on a wide stage, where one point of this picture is larger, or a wall lit from the side throws stripes on itself
    place = place + looks * max(0.012, (blur + 0.75) / scale)
    at = (place.reshape(-1, 3) @ frame.T - middle).astype(np.float32)
    known = np.isfinite(at).all(1) & (np.abs(at[:, :2]) < reach * 0.995).all(1)
    x, y = at[known, 0] * scale + _SHADOWS / 2 - 0.5, _SHADOWS / 2 - 0.5 - at[known, 1] * scale
    free = np.zeros(known.sum(), np.float32)
    steps = [(np.cos(a) * r, np.sin(a) * r) for r, count, shift in ((0.35, 3, 0), (1.0, 6, 0.5)) for a in (np.arange(count) + shift) * 2 * np.pi / count]
    for across, down in steps:
        column = np.clip((x + across * blur).round().astype(np.int32), 0, _SHADOWS - 1)
        row = np.clip((y + down * blur).round().astype(np.int32), 0, _SHADOWS - 1)
        free += shade[row, column] >= -at[known, 2] - 0.012
    out = np.ones(len(at), np.float32)
    out[known] = free / len(steps)
    return out.reshape(place.shape[:2])


def grey(stage: Stage) -> np.ndarray:
    """The stage in its light, smooth at the edges."""
    return _bytes(drawn(stage).lit)


OPEN_FLOOR = 0.67
"""How bright the floor is in the open, so that a ground of its own colour has that colour there."""


def painted(stage: Stage, ground: list[float] | None = None) -> np.ndarray:
    """The stage in the same light, solid things with their own colours. `ground` is the colour of floor and air, red, green, blue from 0 to 1."""
    width, height = stage.size
    eye, frame = view(stage.camera)
    points, looks, faces, whose = _all(stage)
    found = seen((points - eye) @ frame.T, looks, faces, np.arange(len(faces)), width, height, zoom(stage))
    ways = _ways(width, height, zoom(stage)) @ frame
    near, owner, direction = _floor(found, ways, eye)
    place = eye + ways / np.maximum(near, 1e-6)[..., None]
    own = (owner >= 0) & (found.near >= near)
    colour = np.full((height, width, 3), np.nan)
    colour[own] = _dyes(stage, points, faces, whose, found.whose[own], place[own])
    owner = np.where(own, whose[np.maximum(found.whose, 0)], np.where(owner == -1, -1, FLOOR))
    facing = np.where(((direction * ways).sum(-1) > 0)[..., None] & own[..., None], -direction, direction)
    lit = _light(stage, points, faces, whose, place, facing, owner, near, np.clip(-(facing * ways).sum(-1) / np.linalg.norm(ways, axis=-1), 0, 1), colour)
    if ground:
        clear = np.exp(-np.maximum(1 / np.maximum(near, 1e-6) - 8, 0) / 22)
        bare = np.where(owner == -1, 1, np.minimum(lit[..., 0] / OPEN_FLOOR + (1 - clear) * (1 - (0.5 + 0.12 * stage.lamp.strength) / OPEN_FLOOR), 1))
        lit = np.where(own[..., None], lit, bare[..., None] * np.array(ground, np.float32))
    return _bytes(lit)


def _dyes(stage: Stage, points: np.ndarray, faces: np.ndarray, whose: np.ndarray, face: np.ndarray, place: np.ndarray) -> np.ndarray:
    found, count = np.full((len(face), 3), np.nan), 0
    a, b, c = (points[faces[face, n]] for n in range(3))
    for number, thing in enumerate(stage.things):
        first = count
        count += int((whose == number).sum())
        if not thing.of:
            continue
        solid, mine = solids.kept(thing.of), whose[face] == number
        if solid.spots is None or "colour" not in solid.skins:
            continue
        one, two, off = b[mine] - a[mine], c[mine] - a[mine], place[mine] - a[mine]
        aa, ab, bb, ao, bo = ((p * q).sum(-1) for p, q in ((one, one), (one, two), (two, two), (one, off), (two, off)))
        over = np.maximum(aa * bb - ab * ab, 1e-30)
        v, w = np.clip((bb * ao - ab * bo) / over, 0, 1), np.clip((aa * bo - ab * ao) / over, 0, 1)
        spots = solid.spots[solid.faces[face[mine] - first]]
        at = spots[:, 0] + (spots[:, 1] - spots[:, 0]) * v[:, None] + (spots[:, 2] - spots[:, 0]) * w[:, None]
        found[mine] = picked(solid.skins["colour"], at)
    return found


def picked(picture: np.ndarray, at: np.ndarray) -> np.ndarray:
    """The colours at these places of a picture, blended from the four around each."""
    high, wide = picture.shape[:2]
    x, y = np.clip(at[:, 0] * wide - 0.5, 0, wide - 1), np.clip(at[:, 1] * high - 0.5, 0, high - 1)
    left, top = np.minimum(x.astype(int), wide - 2), np.minimum(y.astype(int), high - 2)
    x, y = (x - left)[:, None], (y - top)[:, None]
    return ((picture[top, left] * (1 - x) + picture[top, left + 1] * x) * (1 - y) + (picture[top + 1, left] * (1 - x) + picture[top + 1, left + 1] * x) * y) / 255


def depth(stage: Stage) -> np.ndarray:
    """Near is white. The nearest thing is white and the farthest is almost black, the way depth models tell it."""
    found = drawn(stage).seen
    near, there = found.near, found.near > 0
    if not there.any():
        return np.zeros((*near.shape, 3), np.uint8)
    # a floor right under the camera would take all the white and leave everybody dark
    things = near[there & (found.whose != FLOOR)]
    low, high = near[there].min(), np.quantile(near[there], 0.999)
    high = min(high, np.quantile(things, 0.999) * 1.4) if len(things) else high
    return _bytes(np.where(there, np.clip(0.04 + 0.96 * (near - low) / max(high - low, 1e-6), 0, 1), 0))


def regions(stage: Stage) -> np.ndarray:
    """One flat colour for every thing, black for what is none."""
    whose = drawn(stage).seen.whose
    colours = np.array([*(colour_of(n) for n in range(len(stage.things))), (0, 0, 0)], np.uint8)
    return colours[np.where((whose >= 0) & (whose < len(stage.things)), whose, len(stage.things))]


def bodies(stage: Stage) -> np.ndarray:
    """Only the people, each in its own colour and shaded, on black. Things in front of them cut them off."""
    found = drawn(stage)
    people = [n for n, thing in enumerate(stage.things) if thing.person]
    whose = found.seen.whose
    mine = np.isin(whose, people)
    _, frame = view(stage.camera)
    looks = found.seen.looks @ frame.T
    key, fill = np.array([-0.45, 0.65, -0.62]), np.array([0.7, 0.1, -0.7])
    shade = 0.16 + 0.68 * np.clip(looks @ key, 0, 1) + 0.18 * np.clip(looks @ fill, 0, 1)
    shine = 0.4 * np.clip(looks @ ((key + (0, 0, -1)) / np.linalg.norm(key + (0, 0, -1))), 0, 1) ** 28
    colours = np.array([colour_of(n, 0.42, 0.95) for n in range(max(len(stage.things), 1))], float) / 255
    out = np.where(mine[..., None], colours[np.where(mine, whose, 0)] * shade[..., None] + shine[..., None], 0)
    return (np.clip(out, 0, 1) * 255).round().astype(np.uint8)


def colour_of(number: int, strong: float = 0.75, bright: float = 0.92) -> tuple[int, int, int]:
    red, green, blue = colorsys.hsv_to_rgb((0.09 + number * 0.381966) % 1, strong, bright)
    return round(red * 255), round(green * 255), round(blue * 255)


def skeletons(stage: Stage) -> np.ndarray:
    """The coloured sticks pose models know, for everybody who can be seen. A face turned away has no eyes."""
    from PIL import Image, ImageDraw

    width, height = stage.size
    found = drawn(stage)
    big = 2
    picture = Image.new("RGB", (width * big, height * big))
    pen = ImageDraw.Draw(picture, "RGBA")
    stick = max(width, height) / 1216 * 4 * big
    for points, there in keypoints(stage, found):
        for (one, two), colour in zip(_BONES, _COLOURS):
            if there[one] and there[two]:
                pen.polygon(_stick(points[one] * big, points[two] * big, stick), fill=(*(round(value * 0.6) for value in colour), 255))
        for point, known, colour in zip(points * big, there, _COLOURS):
            if known:
                pen.ellipse([point[0] - stick, point[1] - stick, point[0] + stick, point[1] + stick], fill=colour)
    return np.asarray(picture.resize((width, height), Image.LANCZOS))


def keypoints(stage: Stage, found: Drawn | None = None) -> list[tuple[np.ndarray, np.ndarray]]:
    """Eighteen places of every person in the picture, and which of them are there to be seen."""
    found = found or drawn(stage)
    width, height = stage.size
    eye, frame = view(stage.camera)
    people = []
    for number, one in enumerate(placed(stage).values()):
        if one.figure is None:
            continue
        body = one.figure
        head, turn, scale = body.places["head"], body.frames["head"], body.scale * body.big
        face = [head + turn @ (np.array(place, float) * scale) for place in ((0, 2.2, 6.0), (-1.7, 4.4, 4.6), (1.7, 4.4, 4.6), (-4.4, 3.2, 0), (4.4, 3.2, 0))]
        order = [face[0], (body.places["left_arm"] + body.places["right_arm"]) / 2, *(body.places[f"{side}_{limb}"] for side in ("right", "left") for limb in ("arm", "elbow", "hand")), *(body.places[f"{side}_{limb}"] for side in ("right", "left") for limb in ("leg", "knee", "foot")), *face[1:]]
        ahead = (one.out(np.array(order)) - eye) @ frame.T
        there = ahead[:, 2] > 0.1
        points = np.stack([ahead[:, 0], -ahead[:, 1]], 1) / np.maximum(ahead[:, 2:], 0.1) * zoom(stage) + (width / 2, height / 2)
        looks = (frame @ one.frame @ turn)
        towards = -looks[2]
        there &= np.array([towards[2] > -0.15, *[True] * 13, towards[2] - 0.35 * towards[0] * 1 > 0.0, towards[2] + 0.35 * towards[0] > 0.0, towards[0] < 0.55, towards[0] > -0.55])
        inside = (points >= 0).all(1) & (points < (width, height)).all(1)
        spot = np.clip(points, 0, (width - 1, height - 1)).astype(int)
        owner, in_front = found.seen.whose[spot[:, 1], spot[:, 0]], 1 / np.maximum(found.seen.near[spot[:, 1], spot[:, 0]], 1e-6)
        hidden = inside & (owner != number) & (in_front < ahead[:, 2] - 0.12)
        people.append((points, there & inside & ~hidden))
    return people


def _stick(one: np.ndarray, two: np.ndarray, wide: float) -> list[tuple[float, float]]:
    middle, half = (one + two) / 2, (two - one) / 2
    long = np.linalg.norm(half) or 1
    across = np.array([-half[1], half[0]]) / long * wide
    turn = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    return [tuple(middle + half * np.cos(a) + across * np.sin(a)) for a in turn]


def small(stage: Stage, width: int) -> Stage:
    """The same stage for a smaller picture."""
    share = width / stage.size[0]
    return replace(stage, size=(width, max(16, round(stage.size[1] * share))))


def _bytes(values: np.ndarray) -> np.ndarray:
    values = (np.clip(values, 0, 1) * 255).round().astype(np.uint8)
    return values if values.ndim == 3 else np.repeat(values[..., None], 3, -1)
