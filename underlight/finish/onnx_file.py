"""Runs a small ONNX network with torch, on the processor. ComfyUI's Python has no ONNX runtime, and the detectors are published as ONNX only."""
from __future__ import annotations

import struct
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F

from .broken import Damaged

_TYPES = {1: np.float32, 2: np.uint8, 3: np.int8, 6: np.int32, 7: np.int64, 9: np.bool_, 10: np.float16, 11: np.float64}
_CASTS = {1: torch.float32, 6: torch.int32, 7: torch.int64, 9: torch.bool, 10: torch.float32, 11: torch.float64}


class NotTaught(ValueError):
    """The file is whole, and this reader does not know something in it."""


@dataclass(frozen=True)
class Node:
    kind: str
    takes: tuple[str, ...]
    gives: tuple[str, ...]
    said: dict[str, Any]


class Network:
    """The published file as it is: its weights, its steps, and the names of what goes in and comes out."""

    def __init__(self, path: Path) -> None:
        try:
            graph = next(_children(path.read_bytes(), 7))
            self.weights = dict(_tensor(piece) for piece in _children(graph, 5))
            self.nodes = [_node(piece) for piece in _children(graph, 1)]
            self.takes = next(name for name in (_text(piece, 1) for piece in _children(graph, 11)) if name not in self.weights)
            self.gives = [_text(piece, 1) for piece in _children(graph, 12)]
        except NotTaught:
            raise
        except (ArithmeticError, AttributeError, LookupError, RuntimeError, StopIteration, TypeError, ValueError, struct.error):
            raise Damaged(path) from None
        unknown = {node.kind for node in self.nodes} - _STEPS.keys()
        if unknown:
            raise NotTaught(f"{path.name} needs steps nobody taught this reader: {', '.join(sorted(unknown))}.")

    def __call__(self, picture: torch.Tensor) -> dict[str, torch.Tensor]:
        with torch.inference_mode():
            known: dict[str, Any] = {**self.weights, self.takes: picture, "": None}
            last = {name: place for place, node in enumerate(self.nodes) for name in node.takes}
            for place, node in enumerate(self.nodes):
                made = _STEPS[node.kind](*(known[name] for name in node.takes), **node.said)
                known.update(zip(node.gives, made if isinstance(made, (tuple, list)) else (made,)))
                for name in node.takes:
                    if last[name] == place and name not in self.weights and name not in self.gives:
                        known.pop(name, None)
                known[""] = None
            return {name: known[name] for name in self.gives}


def _fields(data: bytes) -> Iterator[tuple[int, Any]]:
    at, end = 0, len(data)
    while at < end:
        key, at = _number(data, at)
        kind = key & 7
        if key < 8:
            raise ValueError("no field has the number 0")
        if kind == 0:
            value, at = _number(data, at)
        elif kind == 2:
            size, at = _number(data, at)
            value, at = data[at : at + size], at + size
        else:
            size = 4 if kind == 5 else 8
            value, at = data[at : at + size], at + size
        if at > end:
            raise ValueError("cut short")
        yield key >> 3, value


def _number(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value - (1 << 64) if value >> 63 else value, at
        shift += 7


def _children(data: bytes, wanted: int) -> Iterator[bytes]:
    return (value for field, value in _fields(data) if field == wanted)


def _text(data: bytes, wanted: int) -> str:
    return next(_children(data, wanted), b"").decode("utf-8")


def _numbers(given: list[Any]) -> list[int]:
    """Whole numbers, written one by one or packed together."""
    found: list[int] = []
    for value in given:
        if isinstance(value, int):
            found.append(value)
            continue
        at = 0
        while at < len(value):
            number, at = _number(value, at)
            found.append(number)
    return found


def _tensor(data: bytes) -> tuple[str, torch.Tensor]:
    held: dict[int, list[Any]] = {}
    for field, value in _fields(data):
        held.setdefault(field, []).append(value)
    kind, shape = _TYPES[held[2][0]], _numbers(held.get(1, []))
    if 9 in held:
        values = np.frombuffer(held[9][0], np.dtype(kind).newbyteorder("<"))
    elif 4 in held:
        values = np.frombuffer(b"".join(held[4]), "<f4")
    else:
        values = np.array(_numbers(held.get(7) or held.get(5) or []))
    told = torch.from_numpy(values.astype(np.float32 if kind == np.float16 else kind).reshape(shape))
    return held.get(8, [b""])[0].decode("utf-8"), told


def _node(data: bytes) -> Node:
    takes, gives, said, kind = [], [], {}, ""
    for field, value in _fields(data):
        if field == 1:
            takes.append(value.decode("utf-8"))
        elif field == 2:
            gives.append(value.decode("utf-8"))
        elif field == 4:
            kind = value.decode("utf-8")
        elif field == 5:
            name, meant = _attribute(value)
            said[name] = meant
    return Node(kind, tuple(takes), tuple(gives), said)


def _attribute(data: bytes) -> tuple[str, Any]:
    held: dict[int, list[Any]] = {}
    for field, value in _fields(data):
        held.setdefault(field, []).append(value)
    name = held[1][0].decode("utf-8")
    kind = held[20][0]
    if kind == 1:
        return name, struct.unpack("<f", held[2][0])[0]
    if kind == 2:
        return name, held.get(3, [0])[0]
    if kind == 3:
        return name, held.get(4, [b""])[0].decode("utf-8")
    if kind == 4:
        return name, _tensor(held[5][0])[1]
    if kind == 6:
        return name, list(np.frombuffer(b"".join(held.get(7, [])), "<f4"))
    if kind == 7:
        return name, _numbers(held.get(8, []))
    raise NotTaught(f"The attribute {name} is of a kind nobody taught this reader.")


def _padded(picture: torch.Tensor, pads: list[int] | None, auto: str, kernel: list[int], strides: list[int]) -> tuple[torch.Tensor, list[int] | int]:
    """Even borders go to torch as they are, uneven ones are put on first."""
    if auto in ("SAME_UPPER", "SAME_LOWER"):
        need = [max((-(-size // step) - 1) * step + reach - size, 0) for size, step, reach in zip(picture.shape[2:], strides, kernel)]
        first = [(one + (auto == "SAME_LOWER")) // 2 for one in need]
        pads = [*first, *(one - half for one, half in zip(need, first))]
    if not pads:
        return picture, 0
    half = len(pads) // 2
    if pads[:half] == pads[half:]:
        return picture, pads[:half]
    return F.pad(picture, [side for axis in reversed(range(half)) for side in (pads[axis], pads[axis + half])]), 0


def _conv(picture, weight, bias=None, *, strides=(1, 1), pads=None, dilations=(1, 1), group=1, auto_pad="NOTSET", kernel_shape=None):
    picture, border = _padded(picture, pads, auto_pad, [*weight.shape[2:]], [*strides])
    return F.conv2d(picture, weight, bias, tuple(strides), border, tuple(dilations), group)


def _max_pool(picture, *, kernel_shape, strides=(1, 1), pads=None, auto_pad="NOTSET", ceil_mode=0, dilations=(1, 1), storage_order=0):
    if pads and pads[: len(pads) // 2] != pads[len(pads) // 2 :]:
        half = len(pads) // 2
        picture, pads = F.pad(picture, [side for axis in reversed(range(half)) for side in (pads[axis], pads[axis + half])], value=float("-inf")), None
    return F.max_pool2d(picture, tuple(kernel_shape), tuple(strides), pads[: len(pads) // 2] if pads else 0, tuple(dilations), bool(ceil_mode))


def _resize(picture, roi=None, scales=None, sizes=None, *, mode="nearest", coordinate_transformation_mode="half_pixel", **_):
    size = [int(side) for side in sizes[-2:]] if sizes is not None and sizes.numel() else [int(side * float(scale)) for side, scale in zip(picture.shape[-2:], scales[-2:])]
    if mode == "nearest":
        return F.interpolate(picture, size=size, mode="nearest")
    return F.interpolate(picture, size=size, mode="bilinear", align_corners=coordinate_transformation_mode == "align_corners")


def _reshape(value, shape, *, allowzero=0):
    wanted = [int(value.shape[place]) if side == 0 and not allowzero else int(side) for place, side in enumerate(shape)]
    return value.reshape(wanted)


def _slice(value, starts, ends, axes=None, steps=None):
    axes = range(len(starts)) if axes is None else axes.tolist()
    cut = [slice(None)] * value.ndim
    for axis, start, end, step in zip(axes, starts.tolist(), ends.tolist(), [1] * len(starts) if steps is None else steps.tolist()):
        if step < 0:
            raise ValueError("Backward slices are not taught to this reader.")
        cut[axis] = slice(start, end, step)
    return value[tuple(cut)]


def _split(value, sizes=None, *, axis=0, split=None, num_outputs=None):
    if sizes is not None:
        split = sizes.tolist()
    return torch.split(value, split or -(-value.shape[axis] // num_outputs), axis)


def _unsqueeze(value, axes_given=None, *, axes=None):
    wanted = axes if axes_given is None else axes_given.tolist()
    for axis in sorted(axis % (value.ndim + len(wanted)) for axis in wanted):
        value = value.unsqueeze(axis)
    return value


def _squeeze(value, axes_given=None, *, axes=None):
    wanted = axes if axes_given is None else axes_given.tolist()
    return value.squeeze(tuple(wanted)) if wanted else value.squeeze()


def _gather(value, places, *, axis=0):
    return value[places] if axis == 0 and places.ndim == 0 else torch.index_select(value, axis, places.reshape(-1)).reshape(*value.shape[:axis], *places.shape, *value.shape[axis + 1 :])


def _div(one, other):
    return torch.div(one, other, rounding_mode=None if one.is_floating_point() else "trunc")


_STEPS: dict[str, Callable[..., Any]] = {
    "Add": torch.add,
    "BatchNormalization": lambda x, scale, bias, mean, spread, *, epsilon=1e-5, **_: F.batch_norm(x, mean, spread, scale, bias, False, 0.0, epsilon),
    "Cast": lambda x, *, to, **_: x.to(_CASTS[to]),
    "Clip": lambda x, low=None, high=None, *, min=None, max=None: x.clamp(low if low is not None else min, high if high is not None else max),
    "Concat": lambda *several, axis: torch.cat(several, axis),
    "Constant": lambda *, value: value,
    "ConstantOfShape": lambda shape, *, value=None: torch.full(shape.tolist(), 0.0 if value is None else value.item(), dtype=torch.float32 if value is None else value.dtype),
    "Conv": _conv,
    "Div": _div,
    "Exp": torch.exp,
    "Expand": lambda x, shape: x.expand(torch.broadcast_shapes(x.shape, tuple(shape.tolist()))),
    "Gemm": lambda one, other, more=None, *, alpha=1.0, beta=1.0, transA=0, transB=0: alpha * (one.T if transA else one) @ (other.T if transB else other) + (0 if more is None else beta * more),
    "GlobalAveragePool": lambda x: x.mean((2, 3), keepdim=True),
    "HardSigmoid": lambda x, *, alpha=0.2, beta=0.5: (alpha * x + beta).clamp(0, 1),
    "HardSwish": F.hardswish,
    "ReduceMean": lambda x, axes_given=None, *, axes=None, keepdims=1, **_: x.mean(tuple(axes_given.tolist() if axes is None else axes), keepdim=bool(keepdims)),
    "Flatten": lambda x, *, axis=1: x.reshape(int(np.prod(x.shape[:axis])), -1),
    "Floor": torch.floor,
    "Gather": _gather,
    "Identity": lambda x: x,
    "LeakyRelu": lambda x, *, alpha=0.01: F.leaky_relu(x, alpha),
    "MatMul": torch.matmul,
    "MaxPool": _max_pool,
    "Mul": torch.mul,
    "Pow": torch.pow,
    "Range": lambda start, end, step: torch.arange(start.item(), end.item(), step.item(), dtype=start.dtype),
    "Relu": F.relu,
    "Reshape": _reshape,
    "Resize": _resize,
    "Shape": lambda x, **_: torch.tensor(x.shape, dtype=torch.int64),
    "Sigmoid": torch.sigmoid,
    "Slice": _slice,
    "Softmax": lambda x, *, axis=-1: torch.softmax(x, axis),
    "Split": _split,
    "Squeeze": _squeeze,
    "Sub": torch.sub,
    "Tile": lambda x, times: x.repeat(tuple(times.tolist())),
    "Transpose": lambda x, *, perm: x.permute(perm),
    "Unsqueeze": _unsqueeze,
}
