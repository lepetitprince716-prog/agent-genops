from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple, Union

import numpy as np

from .blend import PASS_THROUGH, blend
from .model import Document, Group, Node, checked_nodes, checked_size, clip_runs

STRIP_PIXELS = 1 << 19


class _Rect(NamedTuple):
    left: int
    top: int
    right: int
    bottom: int

    def within(self, outer: _Rect) -> tuple[slice, slice]:
        return (
            slice(self.top - outer.top, self.bottom - outer.top),
            slice(self.left - outer.left, self.right - outer.left),
        )


class _Surface:
    def __init__(self, rect: _Rect) -> None:
        shape = (rect.bottom - rect.top, rect.right - rect.left)
        self.rect = rect
        self.color = np.zeros((*shape, 3), np.float32)
        self.alpha = np.zeros((*shape, 1), np.float32)

    def straight(self) -> tuple[np.ndarray, np.ndarray]:
        return self.color / np.maximum(self.alpha, 1e-6), self.alpha


def _covered(node: Node, window: _Rect) -> _Rect | None:
    if isinstance(node, Group):
        return window
    height, width = node.pixels.shape[:2]
    rect = _Rect(
        max(node.x, window.left),
        max(node.y, window.top),
        min(node.x + width, window.right),
        min(node.y + height, window.bottom),
    )
    return rect if rect.right > rect.left and rect.bottom > rect.top else None


def _isolated(node: Node, rect: _Rect) -> tuple[np.ndarray, np.ndarray]:
    if isinstance(node, Group):
        surface = _Surface(rect)
        _draw(surface, node.children)
        return surface.straight()
    height, width = node.pixels.shape[:2]
    own = _Rect(node.x, node.y, node.x + width, node.y + height)
    pixels = node.pixels[rect.within(own)].astype(np.float32) / 255
    return pixels[..., :3], pixels[..., 3:]


def _mode(node: Node) -> str:
    return "normal" if node.blend == PASS_THROUGH else node.blend


def _paint(
    surface: _Surface, rect: _Rect, color: np.ndarray, alpha: np.ndarray, mode: str
) -> None:
    area = rect.within(surface.rect)
    under, under_alpha = surface.color[area], surface.alpha[area]
    if mode != "normal":
        backdrop = np.minimum(1, under / np.maximum(under_alpha, 1e-6))
        color = color + under_alpha * (blend(mode, backdrop, color) - color)
    under += alpha * (color - under)
    under_alpha += alpha * (1 - under_alpha)


def _draw(surface: _Surface, nodes: Sequence[Node]) -> None:
    for base, clips in clip_runs(nodes):
        if not base.visible or base.opacity == 0:
            continue
        if isinstance(base, Group) and base.blend == PASS_THROUGH and not clips:
            _draw_through(surface, base)
            continue
        rect = _covered(base, surface.rect)
        if rect is None:
            continue
        color, alpha = _isolated(base, rect)
        for clip in clips:
            part = _covered(clip, rect) if clip.visible else None
            if part is None:
                continue
            clip_color, clip_alpha = _isolated(clip, part)
            target = color[part.within(rect)]
            mixed = blend(_mode(clip), np.clip(target, 0, 1), clip_color)
            target += clip_alpha * clip.opacity * (mixed - target)
        _paint(surface, rect, color, alpha * base.opacity, _mode(base))


def _draw_through(surface: _Surface, group: Group) -> None:
    if group.opacity == 1:
        _draw(surface, group.children)
        return
    color, alpha = surface.color.copy(), surface.alpha.copy()
    _draw(surface, group.children)
    surface.color = color + group.opacity * (surface.color - color)
    surface.alpha = alpha + group.opacity * (surface.alpha - alpha)


def _strip(nodes: Sequence[Node], width: int, top: int, bottom: int) -> np.ndarray:
    surface = _Surface(_Rect(0, top, width, bottom))
    _draw(surface, nodes)
    color, alpha = surface.straight()
    return np.clip(np.concatenate([color, alpha], axis=2), 0, 1)


def strips(nodes: Sequence[Node], size: tuple[int, int]) -> Iterator[np.ndarray]:
    width, height = size
    rows = max(1, STRIP_PIXELS // width)
    workers = min(4, os.cpu_count() or 1)
    with ThreadPoolExecutor(workers) as pool:
        for first in range(0, height, rows * workers):
            tops = range(first, min(first + rows * workers, height), rows)
            yield from pool.map(
                lambda top: _strip(nodes, width, top, min(top + rows, height)), tops
            )


def flatten(
    source: Union[Document, Sequence[Node]], size: tuple[int, int] | None = None
) -> np.ndarray:
    """Merge layers, listed from the bottom up, into float32 straight-alpha RGBA."""
    if isinstance(source, Document):
        nodes, size = source.layers, size or source.size
    else:
        nodes = checked_nodes(source)
        if size is None:
            raise ValueError("size (width, height) is required when merging a list of layers")
    width, height = checked_size(size)
    result = np.empty((height, width, 4), np.float32)
    top = 0
    for strip in strips(nodes, (width, height)):
        result[top : top + len(strip)] = strip
        top += len(strip)
    return result
