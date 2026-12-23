"""From which side the picture showed the thing, on what ground it stood there, and its colours brought back to those of the picture."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from .glb import Solid

_BLACK = 6
_SIDE = 72
_PLACES = 24_000
_FAR = 3.4
"""How many times its own radius away one stands, as the picture models take it."""
_UPS = (-15, 0, 15, 30, 48)
_LOWEST, _HIGHEST = -4, 60
_ALIKE = 1.15
"""Two is the picture itself. Below this the side was not recognised, and nothing is concluded from it."""


@dataclass(frozen=True)
class _Cloud:
    places: np.ndarray
    dyes: np.ndarray


def like(solid: Solid, cut: np.ndarray, picture: np.ndarray | None = None) -> Solid:
    """`cut` is the thing on black, `picture` the whole of it. The model begins from the side one knows, in the colours one knows."""
    known = _known(cut)
    if known is None or solid.spots is None or "colour" not in solid.skins:
        return solid
    cloud = _cloud(solid)
    turn, up, alike = _found(cloud, *known)
    shown: dict[str, Any] = {} if picture is None else {"ground": ground(picture)}
    if alike < _ALIKE:
        return replace(solid, shown=shown)
    shown |= {"turn": round(turn % 360, 1), "up": round(float(np.clip(up, _LOWEST, _HIGHEST)), 1)}
    dyed = _dyed(solid.skins["colour"], _seen(cloud, turn, up), known)
    return replace(solid, shown=shown, skins={**solid.skins, "colour": _without_strangers(dyed, cut[cut.max(-1) > _BLACK])})


def ground(picture: np.ndarray) -> list[float]:
    """The colour around the edge of the picture, neither black nor glaring."""
    high, wide = picture.shape[:2]
    band = max(2, min(high, wide) // 16)
    edge = np.concatenate([part.reshape(-1, 3) for part in (picture[:band], picture[-band:], picture[:, :band], picture[:, -band:])])
    colour = np.median(edge, 0) / 255
    bright = float(colour.max())
    return [round(float(value), 3) for value in colour * np.clip(bright, 0.24, 0.92) / max(bright, 1e-3)] if bright > 0.02 else [0.24, 0.24, 0.24]


def _known(cut: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    there = cut.max(-1) > _BLACK
    if there.mean() < 0.002:
        return None
    rows, columns = np.flatnonzero(there.any(1)), np.flatnonzero(there.any(0))
    cut, there = (one[rows[0] : rows[-1] + 1, columns[0] : columns[-1] + 1] for one in (cut, there))
    high, wide = there.shape
    share = max(high, wide) / _SIDE
    at = [np.minimum(((np.arange(_SIDE) - (_SIDE - long / share) / 2 + 0.5) * share).astype(int), 10**6) for long in (high, wide)]
    inside = ((at[0] >= 0) & (at[0] < high))[:, None] & ((at[1] >= 0) & (at[1] < wide))
    rows, columns = (np.clip(one, 0, long - 1) for one, long in zip(at, (high, wide)))
    there = inside & there[rows][:, columns]
    return _softened(cut[rows][:, columns] / 255, there), there


def _cloud(solid: Solid) -> _Cloud:
    from ..stage.pictures import picked

    chance = np.random.default_rng(5)
    corners = solid.points[solid.faces]
    wide = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    faces = chance.choice(len(corners), _PLACES, p=wide / wide.sum())
    a, b = np.sqrt(chance.random(_PLACES)), chance.random(_PLACES)
    share = np.stack([1 - a, a * (1 - b), a * b], 1)[..., None]
    places = (corners[faces] * share).sum(1)
    places -= (places.min(0) + places.max(0)) / 2
    return _Cloud(places / np.linalg.norm(places, axis=1).max(), picked(solid.skins["colour"], (solid.spots[solid.faces[faces]] * share).sum(1)))


def _seen(cloud: _Cloud, turn: float, up: float) -> tuple[np.ndarray, np.ndarray]:
    """The cloud from there, as large in its square as the cut-out is in its own."""
    a, b = np.radians(turn), np.radians(up)
    ahead = np.array([np.sin(a) * np.cos(b), np.sin(b), np.cos(a) * np.cos(b)])
    right = np.array([np.cos(a), 0, -np.sin(a)])
    near = cloud.places @ ahead
    flat = np.stack([cloud.places @ right, -(cloud.places @ np.cross(ahead, right))], 1) / (_FAR - near)[:, None]
    low, high = flat.min(0), flat.max(0)
    spots = ((flat - (low + high) / 2) / (high - low).max() * (_SIDE - 1) + _SIDE / 2).astype(int).clip(0, _SIDE - 1)
    order = np.argsort(near)
    at = spots[order, 1] * _SIDE + spots[order, 0]
    colour, there = np.zeros((_SIDE * _SIDE, 3)), np.zeros(_SIDE * _SIDE, bool)
    colour[at], there[at] = cloud.dyes[order], True
    there = there.reshape(_SIDE, _SIDE)
    return _softened(colour.reshape(_SIDE, _SIDE, 3), there), there


def _alike(one: tuple[np.ndarray, np.ndarray], other: tuple[np.ndarray, np.ndarray]) -> float:
    """How much the outlines cover each other, and how far bright and dark, red and blue lie in the same places."""
    both = one[1] & other[1]
    if both.sum() < 40:
        return 0.0
    a, b = (part[0][both] - part[0][both].mean(0) for part in (one, other))
    return float(both.sum() / (one[1] | other[1]).sum() + (a * b).sum() / max(np.sqrt((a * a).sum() * (b * b).sum()), 1e-9))


def _found(cloud: _Cloud, picture: np.ndarray, there: np.ndarray) -> tuple[float, float, float]:
    def tried(turns: Any, ups: Any) -> list[tuple[float, float, float]]:
        return sorted(((_alike(_seen(cloud, turn, up), (picture, there)), turn, up) for turn in turns for up in ups), reverse=True)

    best = tried(range(0, 360, 10), _UPS)[:4]
    for step in (5, 2):
        best = sorted((one for _, turn, up in best[:3] for one in tried((turn - step, turn, turn + step), (up - step, up, up + step))), reverse=True)
    alike, turn, up = best[0]
    return turn, up, alike


def _dyed(skin: np.ndarray, seen: tuple[np.ndarray, np.ndarray], known: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """The tints of the picture. How bright a place is stays, because the picture has its light and its shade in that."""
    both = seen[1] & known[1]
    made, wanted = (part[0][both] for part in (seen, known))
    wanted = wanted * (made @ _BRIGHT + 0.02)[:, None] / (wanted @ _BRIGHT + 0.02)[:, None]
    held = len(made) * 0.004
    change = np.linalg.solve(made.T @ made + held * np.eye(3), made.T @ (wanted - made)) + np.eye(3)
    flat = skin.reshape(-1, 3).astype(np.float32) / 255
    new = np.clip(flat @ change.astype(np.float32), 0, None)
    new *= ((flat @ _BRIGHT.astype(np.float32) + 1e-4) / (new @ _BRIGHT.astype(np.float32) + 1e-4))[:, None]
    return (np.clip(new, 0, 1) * 255).round().astype(np.uint8).reshape(skin.shape)


def _without_strangers(skin: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Where the picture does not show it, the model leaves specks in tints nobody painted. Those go to the nearest tint of the picture, as bright as they were."""
    from scipy.spatial import cKDTree

    places, times = np.unique(np.round(known / 255 @ _APART / _GRAIN).astype(int), axis=0, return_counts=True)
    tints = places[times >= max(3, len(known) * 0.004)] * _GRAIN
    if not len(tints):
        return skin
    steps = (np.arange(64) + 0.5) / 64
    every = np.stack(np.meshgrid(steps, steps, steps, indexing="ij"), -1).reshape(-1, 3)
    far, which = cKDTree(tints).query(every @ _APART)
    pulled = np.clip((far - _NEAR_ENOUGH) / np.maximum(far, 1e-9), 0, 1)[:, None] * (tints[which] - every @ _APART) * (0, 1, 1)
    change = (pulled @ np.linalg.inv(_APART) * 255).astype(np.float32)
    at = (skin // 4).astype(int)
    return np.clip(skin + change[(at[..., 0] * 64 + at[..., 1]) * 64 + at[..., 2]], 0, 255).round().astype(np.uint8)


def _softened(colour: np.ndarray, there: np.ndarray) -> np.ndarray:
    """Every place with its neighbours, because the two never lie on each other to the point."""
    whole, share = np.where(there[..., None], colour, 0), there.astype(float)
    for axis in (0, 1):
        whole, share = (sum(np.roll(one, by, axis) for by in (-2, -1, 0, 1, 2)) for one in (whole, share))
    return whole / np.maximum(share, 1e-9)[..., None]


_BRIGHT = np.array([0.299, 0.587, 0.114])
_APART = np.array([[0.299 * 0.35, 1, 0.5], [0.587 * 0.35, -1, 0.5], [0.114 * 0.35, 0, -1]])
"""Turns red, green, blue into brightness, which counts a third here, red against green, and yellow against blue."""
_GRAIN = 0.025
_NEAR_ENOUGH = 0.015
