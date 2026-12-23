"""Everything in a job that somebody could turn, under the names the world knows, the most telling first."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from math import floor
from typing import Any, Literal

from ..cards.dials import whole
from .wiring import Place, Port, Wiring, is_link

Kind = Literal["number", "choice", "switch", "words"]
_NAMES = {
    "sampler_name": "sampler", "noise_seed": "seed", "strength_model": "lora_strength", "lora_strength": "lora_strength", "upscale_by": "upscale", "scale_by": "upscale", "scale": "upscale",
    "frame_rate": "fps", "video_frames": "length", "num_frames": "length", "frames": "length", "upscale_model": "upscale_model", "ckpt_name": "checkpoint", "unet_name": "model",
}
_WORTH = {
    "denoise": 95, "width": 92, "height": 92, "length": 91, "control_strength": 88, "upscale": 86, "cfg": 85, "guidance": 84, "steps": 80, "lora_strength": 78, "megapixels": 74, "resolution": 74,
    "sampler": 70, "scheduler": 62, "fps": 55, "duration": 90, "shift": 40, "weight": 76, "strength": 72, "blend_factor": 60, "bbox_threshold": 45, "guide_size": 44, "end_percent": 42, "start_percent": 38, "batch_size": 36,
}
_LEFT_IN = {"filename_prefix", "device", "weight_dtype", "control_after_generate", "type", "crop", "save_output", "format", "clip_name", "clip_name1", "clip_name2", "clip_name3", "vae_name", "strength_clip", "speak_and_recognation", "add_noise", "return_with_leftover_noise", "upload"}
_REACH: dict[str, tuple[float, float, float]] = {
    "cfg": (1, 15, 0.1), "guidance": (1, 10, 0.1), "denoise": (0, 1, 0.01), "lora_strength": (-1, 2, 0.05), "control_strength": (0, 2, 0.05), "weight": (0, 2, 0.05), "strength": (0, 2, 0.05),
    "upscale": (1, 4, 0.25), "megapixels": (0.25, 8, 0.25), "start_percent": (0, 1, 0.01), "end_percent": (0, 1, 0.01), "shift": (0, 15, 0.1),
}
_FILES = re.compile(r"\.(safetensors|ckpt|pt|pth|bin|gguf|onnx|sft)$", re.I)


@dataclass(frozen=True)
class Knob:
    """`base` is the name the world has for it, and `of` the part it sits on when there are several of that name. `to` lists every `part.input` it moves."""

    id: str
    base: str
    kind: Kind
    value: Any
    to: tuple[str, ...]
    of: str = ""
    low: float = 0
    high: float = 0
    step: float = 0
    options: tuple[str, ...] = ()
    worth: int = 0


def kept(knob: Knob) -> dict[str, Any]:
    """A setting that stays inside a card, with everything it takes to put it out later. Long lists of files stay with ComfyUI."""
    known = {"id": knob.id, "base": knob.base, "kind": knob.kind, "value": knob.value, "to": list(knob.to)}
    return {**known, **({"low": knob.low, "high": knob.high, "step": knob.step} if knob.kind == "number" else {}), **({"options": list(knob.options[:5])} if knob.options else {})}


def of_kept(told: dict[str, Any]) -> Knob:
    return Knob(**{**told, "to": tuple(told["to"]), "options": tuple(told.get("options", ()))})


def find(wiring: Wiring) -> list[Knob]:
    steers = {part: sampler for sampler in reversed(wiring.samplers) for part in wiring.steered_by(sampler)}
    turn = {sampler: number for number, sampler in enumerate(wiring.samplers)}
    wanted, avoided = wiring.words()
    texts = {*wanted, *avoided, *((name, port) for name, port, _ in wiring.media())}
    found: list[Knob] = []
    for (name, port), consumers in _written(wiring).items():
        if (name, port) in texts or port in _LEFT_IN:
            continue
        for part, its in consumers[:1]:
            said = wiring.port(part, its)
            said = said if said.kind != "*" else wiring.port(name, port)
            made = _knob(wiring, wiring.graph[name]["inputs"][port], _base(wiring, part, its), said)
            if made:
                sampler = steers.get(part, "")
                worth = made.worth - (6 * turn[sampler] if sampler and made.base != "denoise" else 0) - (0 if part in steers or made.worth > 30 else 4)
                found.append(replace(made, to=(f"{name}.{port}",), of=wiring.shown(sampler or part), worth=worth))
    return _told_apart(_together(found, wiring))


def seeds(wiring: Wiring) -> list[Place]:
    """Every place a new try rolls. Parts that share one place count once."""
    places = []
    for name, node in wiring.graph.items():
        for port in node["inputs"]:
            if port in ("seed", "noise_seed") and (origin := wiring.origin(name, port)) and isinstance(wiring.graph[origin[0]]["inputs"][origin[1]], (int, float)):
                places.append(origin)
    return sorted(dict.fromkeys(places), key=lambda place: wiring.depth[place[0]])


def _written(wiring: Wiring) -> dict[Place, list[Place]]:
    """Each value that stands somewhere in the job, and the inputs it reaches."""
    found: dict[Place, list[Place]] = {}
    for name, node in wiring.graph.items():
        for port, value in node["inputs"].items():
            if is_link(value, wiring.graph):
                origin = wiring.origin(name, port)
                if origin:
                    found.setdefault(origin, []).insert(0, (name, port))
            else:
                found.setdefault((name, port), []).append((name, port))
    return {place: [*dict.fromkeys(ends)] for place, ends in found.items()}


def _base(wiring: Wiring, part: str, port: str) -> str:
    kind = wiring.graph[part]["class_type"].lower()
    if port == "strength" and "control" in kind:
        return "control_strength"
    if port in ("lora_name", "lora"):
        return "lora"
    if (size := re.fullmatch(r"(?:empty_)latent_(width|height)|(width|height)_override", port)) and (found := size[1] or size[2]):
        return found
    return _NAMES.get(port, re.sub(r"[^a-z0-9]+", "_", port.lower()).strip("_") or "value")


def _knob(wiring: Wiring, value: Any, base: str, said: Port) -> Knob | None:
    if base == "seed" or value is None or isinstance(value, (list, dict)):
        return None
    if isinstance(value, bool):
        return Knob(base, base, "switch", value, (), worth=_WORTH.get(base, 24))
    if isinstance(value, (int, float)):
        if said.kind not in ("INT", "FLOAT", "*"):
            return None
        low, high, step = _reach(base, value, said)
        idle = base in ("cfg", "denoise") and value == 1  # a model made for CFG 1, and a drawing that starts from nothing
        return Knob(base, base, "number", value, (), low=low, high=high, step=step, worth=1 if idle else _WORTH.get(base, 28)) if high > low else None
    options = tuple(str(option) for option in said.options)
    if said.kind == "COMBO" and options:
        file = _FILES.search(str(value))
        return Knob(base, base, "choice", value, (), options=options, worth=_WORTH.get(base, 26 if base in ("model", "checkpoint", "lora") else 12 if file else 20))
    return Knob(base, base, "words", value, (), worth=34 if said.more.get("multiline") else 8) if said.kind == "STRING" else None


def _reach(base: str, value: float, said: Port) -> tuple[float, float, float]:
    """A stretch one can turn by hand. A node often allows everything up to ten thousand."""
    given = said.more
    least, most = _number(given.get("min"), 0), _number(given.get("max"), 10**9)
    counts = said.kind == "INT" or isinstance(value, int) and said.kind == "*"
    step = _number(given.get("step"), 1 if counts else 0.05) or (1 if counts else 0.05)
    if base in _REACH:
        low, high, step = _REACH[base]
    elif base == "steps":
        low, high, step = 1, max(50, 2 * value), 1
    elif base in ("width", "height"):
        low, high, step = 256, max(2048, 2 * value), max(step, 8)
    elif most - least <= 100 * step or most <= 1:
        low, high = least, most
    else:
        low, high = (value / 4, value * 4) if value > 0 else (least, min(most, 100 * step))
        low = round(low / step) * step
        high = round(high / step) * step
    low, high = max(min(low, value), least), min(max(high, value), most)
    # The value it was tried at has to stay reachable, so the steps are counted from there.
    low = round(value - floor((value - low) / step + 1e-9) * step, 6)
    return whole(low), whole(high), step


def _number(given: Any, otherwise: float) -> float:
    return given if isinstance(given, (int, float)) and not isinstance(given, bool) and given == given else otherwise


def _together(found: list[Knob], wiring: Wiring) -> list[Knob]:
    """One name moves every part that has to stay alike: both numbers of one size, and the same setting on two halves of one drawing."""
    joined: dict[tuple[Any, ...], Knob] = {}
    for knob in found:
        part = knob.to[0].rpartition(".")[0]
        alike = knob.base in ("width", "height", "length", "fps", "megapixels") or knob.base in ("steps", "cfg", "sampler", "scheduler") and _halves(wiring)
        key = (knob.base, str(knob.value)) if alike else (knob.base, part, knob.to)
        joined[key] = replace(joined[key], to=(*joined[key].to, *knob.to), of="") if key in joined else knob
    return list(joined.values())


def _halves(wiring: Wiring) -> bool:
    """Two samplers that share the steps of one drawing: the second goes on where the first one stopped."""
    ports = [wiring.graph[name]["inputs"].keys() for name in wiring.samplers]
    return len(ports) == 2 and all({"start_at_step", "end_at_step"} <= its for its in ports)


def _told_apart(found: list[Knob]) -> list[Knob]:
    found.sort(key=lambda knob: -knob.worth)
    count: dict[str, int] = {}
    named = []
    several = {base for base in {knob.base for knob in found} if sum(knob.base == base for knob in found) > 1}
    for knob in found:
        count[knob.base] = number = count.get(knob.base, 0) + 1
        named.append(replace(knob, id=knob.base if number == 1 else f"{knob.base}_{number}", of=knob.of if knob.base in several else ""))
    return named
