"""The pile of layers as it lies in the PSD: the ground, every thing with its name, and above them the light somebody set."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from ..layers import Group, Layer, flatten
from .stack import met


@dataclass(frozen=True)
class Names:
    lines: str = "Lines"
    colour: str = "Colour"
    shade: str = "Shade"
    light: str = "Light"


@dataclass(frozen=True)
class Drawn:
    """What a coloured drawing is made of: the colours without its lines, and the lines with nothing behind them, 0 to 1."""

    colours: np.ndarray
    lines: np.ndarray


def piled(picture: np.ndarray, layers: Sequence[tuple[str, np.ndarray]], drawn: Drawn | None, lit: np.ndarray | None, names: Names = Names()) -> list[Layer | Group]:
    """`layers` are RGBA from the back to the front. Together they are `picture`, or `lit` where that is given."""
    size = picture.shape[1], picture.shape[0]
    nodes = [_leaf(name, pixels) for name, pixels in layers]
    if drawn:
        nodes = [_split(node, drawn, names) for node in nodes]
        wrong = (_bytes(nodes, size) != picture).any(-1)
        if wrong.any():
            nodes = [_mended(node, wrong) for node in nodes]
    if lit is not None:
        nodes += _light(flatten(nodes, size)[..., :3].astype(np.float64) * 255, lit, names)
    return nodes


def whole(pixels: np.ndarray) -> np.ndarray:
    """With a cover, for a ground that has none."""
    return pixels if pixels.shape[2] == 4 else np.dstack([pixels, np.full(pixels.shape[:2], 255, np.uint8)])


def _leaf(name: str, pixels: np.ndarray) -> Layer:
    """Only as large as what is on it."""
    rows, columns = np.flatnonzero(pixels[..., 3].any(1)), np.flatnonzero(pixels[..., 3].any(0))
    if not len(rows):
        return Layer(name, pixels[:1, :1])
    left, top = int(columns[0]), int(rows[0])
    return Layer(name, pixels[top : rows[-1] + 1, left : columns[-1] + 1], left, top)


def _split(leaf: Layer, drawn: Drawn, names: Names) -> Layer | Group:
    """The same leaf as colour with the lines clipped to it."""
    height, width = leaf.pixels.shape[:2]
    place = slice(leaf.y, leaf.y + height), slice(leaf.x, leaf.x + width)
    ink, colour = drawn.lines[place], np.rint(np.clip(drawn.colours[place], 0, 1) * 255)
    # Where the ground was painted in or the thing's own colour was reckoned, the drawing says nothing about it.
    its = np.abs(colour * (1 - ink[..., 3:]) + ink[..., :3] * ink[..., 3:] * 255 - leaf.pixels[..., :3]).max(-1) < 24
    inked = its & (ink[..., 3] > 0.01)
    if not inked.any():
        return leaf
    below = np.where(its[..., None], colour, leaf.pixels[..., :3]).astype(np.uint8)
    lines = np.zeros_like(leaf.pixels)
    off = its & (below != leaf.pixels[..., :3]).any(-1)
    cover, shade = met(leaf.pixels[..., :3][off].astype(np.float64), below[off].astype(np.float64), np.maximum(np.rint(ink[..., 3][off] * 255), 1) / 255.0)
    lines[off] = np.concatenate([shade, np.rint(cover[:, None] * 255)], 1)
    return Group(leaf.name, [Layer(names.colour, np.dstack([below, leaf.pixels[..., 3]]), leaf.x, leaf.y), Layer(names.lines, lines, leaf.x, leaf.y, clipped=True)])


def _mended(node: Layer | Group, wrong: np.ndarray) -> Layer | Group:
    """Where rounding twice went astray the colour is that of the leaf before it was split, and no line lies on it."""
    if isinstance(node, Layer):
        return node
    colour, lines = node.children
    height, width = colour.pixels.shape[:2]
    here = wrong[colour.y : colour.y + height, colour.x : colour.x + width]
    share = lines.pixels[..., 3:] / 255.0
    whole = np.rint(colour.pixels[..., :3] + (lines.pixels[..., :3].astype(np.float64) - colour.pixels[..., :3]) * share).astype(np.uint8)
    below, above = colour.pixels.copy(), lines.pixels.copy()
    below[here, :3], above[here] = whole[here], 0
    return Group(node.name, [replace(colour, pixels=below), replace(lines, pixels=above)])


def _light(below: np.ndarray, lit: np.ndarray, names: Names) -> list[Layer]:
    """What a lamp took away as one layer that multiplies, and what it gave as one that adds."""
    want = lit[..., :3].astype(np.float64)
    shade = np.floor(np.clip(np.divide(want, below, out=np.full_like(want, 1.0), where=below > 0), 0, 1) * 255)
    dark = below * shade / 255
    light = np.rint(np.clip(want - dark, 0, 255))
    for step in range(1, 4):
        off = np.abs(dark + light - want) > 0.35
        if not off.any():
            break
        other = np.maximum(shade - step, 0)
        its = below * other / 255
        given = np.rint(np.clip(want - its, 0, 255))
        better = off & (np.abs(its + given - want) < np.abs(dark + light - want))
        shade, dark, light = np.where(better, other, shade), np.where(better, its, dark), np.where(better, given, light)
    solid = np.full(want.shape[:2], 255)
    return [Layer(names.shade, np.dstack([shade, solid]).astype(np.uint8), blend="multiply"), Layer(names.light, np.dstack([light, solid]).astype(np.uint8), blend="add")]


def _bytes(nodes: Sequence[Layer | Group], size: tuple[int, int]) -> np.ndarray:
    return np.rint(flatten(nodes, size)[..., :3] * 255).astype(np.uint8)
