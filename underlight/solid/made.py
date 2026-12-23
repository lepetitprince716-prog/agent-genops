"""A small thing for tests and for trying the page without a model: a striped jug, turned on a wheel, with a handle on its right."""
from __future__ import annotations

import numpy as np

from .glb import Bone, Solid


def jug(around: int = 64) -> Solid:
    outline = np.array([(0, 0), (0.3, 0), (0.42, 0.1), (0.45, 0.35), (0.34, 0.62), (0.22, 0.78), (0.24, 0.95), (0.2, 0.94), (0.18, 0.78), (0, 0.76)])
    steps = np.linspace(0, len(outline) - 1, 90)
    outline = np.stack([np.interp(steps, range(len(outline)), outline[:, n]) for n in range(2)], 1)
    body = _tube([(0, y, 0) for _, y in outline], [r for r, _ in outline], around)
    bend = np.linspace(-1.35, 1.35, 40)
    handle = _tube([(0.36 + 0.26 * np.cos(a), 0.52 + 0.27 * np.sin(a), 0) for a in bend], [0.045] * 40, 16, np.stack([-np.sin(bend), np.cos(bend), 0 * bend], 1))
    points = np.concatenate([body[0], handle[0]])
    spots = np.concatenate([body[2] * (0.72, 1), handle[2] * (0.25, 1) + (0.75, 0)]).astype(np.float32)
    faces = np.concatenate([body[1], handle[1] + len(body[0])])
    y, x = np.mgrid[0:256, 0:256]
    colour = np.where(((x // 20) % 2 == 0)[..., None], (38, 74, 132), (236, 226, 204)).astype(np.uint8)
    colour[:, 190:] = (196, 74, 40)
    colour[60:90, :20] = (240, 190, 40)
    return Solid(points * 0.2, faces, None, spots, {"colour": colour})


def _tube(middles, wide, around: int, along=None):
    middles, turn = np.array(middles, float), np.linspace(0, 2 * np.pi, around + 1)
    along = np.tile((0, 1.0, 0), (len(middles), 1)) if along is None else along
    side = np.cross(along, (0, 0, 1.0))
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    rings = middles[:, None] + np.array(wide)[:, None, None] * (side[:, None] * np.cos(turn)[None, :, None] + np.array((0, 0, 1.0)) * np.sin(turn)[None, :, None])
    row, step = (grid.ravel() for grid in np.meshgrid(range(len(middles) - 1), range(around), indexing="ij"))
    here, over = row * (around + 1) + step, (row + 1) * (around + 1) + step
    spots = np.stack(np.meshgrid(np.linspace(0, 1, around + 1), np.linspace(1, 0, len(middles))), -1).reshape(-1, 2)
    return rings.reshape(-1, 3), np.concatenate([np.stack([here, over, here + 1], 1), np.stack([here + 1, over, over + 1], 1)]), spots


def with_bones(solid: Solid) -> Solid:
    """Two bones, one above the other, and a skin that goes over from one to the other half way up."""
    high = solid.size[1]
    share = np.clip((solid.points[:, 1] / high - 0.4) / 0.2, 0, 1)
    held = np.stack([1 - share, share, 0 * share, 0 * share], 1).astype(np.float32)
    rests = np.stack([np.eye(4), np.eye(4)])
    rests[1, 1, 3] = -high / 2
    from dataclasses import replace

    return replace(solid, bones=(Bone("low", -1, (0, 0, 0)), Bone("high", 0, (0, float(high / 2), 0))), held_by=np.tile((0, 1, 0, 0), (len(solid.points), 1)), held=held, rests=rests)
