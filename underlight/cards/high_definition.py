"""The same picture in 4K, in one run: drawn, gone over once more somewhat larger where the model gains by it, enlarged."""
from __future__ import annotations

from typing import Any

from ..hub import Call
from . import batch, beginning, shelf, timing
from .dials import SIZE

CARD = "enlarge"
_FOLD = 16
_OTHER_GRAIN = 1000
"""The second pass gets another seed: the same grain twice leaves marks."""


def is_here() -> bool:
    return CARD in shelf.cards()


def enlarging(choice: shelf.Choice) -> shelf.Choice:
    return shelf.card(CARD).choice(batch.recipe(choice)["hd"]["enlarge"])


def scale_of(choice: shelf.Choice, settings: dict[str, Any]) -> float:
    return min(max(batch.recipe(choice)["hd"]["longest"] / max(settings[side] for side in SIZE), 1), 4)


def size_of(choice: shelf.Choice, settings: dict[str, Any]) -> dict[str, int]:
    return {side: round(settings[side] * scale_of(choice, settings)) for side in SIZE}


def seconds(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], count: int) -> float:
    """What comes after the standard picture, or 0 when nobody knows."""
    how = batch.recipe(choice)["hd"]
    larger = shelf.card(CARD)
    again = timing.expected(call, card, choice, {**settings, **_larger(settings, how), "steps": settings.get("steps", 1) * how["denoise"]}) if how["denoise"] else 0
    grown = timing.expected(call, larger, enlarging(choice), {"scale": scale_of(choice, settings)}, size=tuple(settings[side] for side in SIZE))
    return round((again + grown) * count, 1) if grown and (again or not how["denoise"]) else 0


def put_on(call: Call, graph: dict[str, Any], choice: shelf.Choice, settings: dict[str, Any]) -> tuple[dict[str, Any], str, str]:
    """The graph with what comes after the picture, the node that saves the picture of today, and the one that saves the large one."""
    how = batch.recipe(choice)["hd"]
    save = next(name for name, node in graph.items() if "filename_prefix" in node["inputs"])
    small = graph[save]["inputs"]["images"]
    whole, last = dict(graph), small
    if how["denoise"]:
        again, last = _once_more(graph, small, _larger(settings, how), how["denoise"])
        whole |= again
    larger, its = shelf.card(CARD), enlarging(choice)
    grown = larger.in_comfy(call, its, larger.graph(its, {"scale": scale_of(choice, settings)}))
    begins = next(name for name, node in grown.items() if node["class_type"] == "LoadImage")

    def fed(port: str, value: Any) -> Any:
        if not isinstance(value, list) or value[0] not in grown:
            return value
        return (small if port == "original" else last) if value[0] == begins else [f"hd_{value[0]}", value[1]]

    whole |= {f"hd_{name}": {**node, "inputs": {port: fed(port, value) for port, value in node["inputs"].items()}} for name, node in grown.items() if name != begins}
    return whole, save, next(f"hd_{name}" for name, node in grown.items() if "filename_prefix" in node["inputs"])


def _larger(settings: dict[str, Any], how: dict[str, Any]) -> dict[str, int]:
    return {side: round(settings[side] * how["larger"] / _FOLD) * _FOLD for side in SIZE}


def _once_more(graph: dict[str, Any], small: list[Any], size: dict[str, int], denoise: float) -> tuple[dict[str, Any], list[Any]]:
    """The last part of the same steps, over the picture at this size."""
    draws = next(name for name, node in graph.items() if "latent_image" in node["inputs"])
    develops = small[0]
    developer = graph[develops]["inputs"]["vae"]
    inputs = dict(graph[draws]["inputs"], latent_image=["hd_begun", 0])
    more: dict[str, Any] = {
        "hd_larger": {"class_type": "ImageScale", "inputs": {"image": small, "upscale_method": "lanczos", **size, "crop": "disabled"}},
        "hd_begun": {"class_type": "VAEEncode", "inputs": {"pixels": ["hd_larger", 0], "vae": developer}},
        "hd_again": {"class_type": graph[draws]["class_type"], "inputs": inputs},
        "hd_develop": {"class_type": graph[develops]["class_type"], "inputs": {**graph[develops]["inputs"], "samples": ["hd_again", 0]}},
    }
    if "steps" in inputs:
        seed = "seed" if "seed" in inputs else "noise_seed"
        inputs[seed] += _OTHER_GRAIN
        more["hd_again"] = beginning.with_its_last_steps(more["hd_again"], denoise)
    else:
        grain, steps = graph[inputs["noise"][0]], _all_steps(graph, inputs["sigmas"])
        more["hd_grain"] = {**grain, "inputs": {**grain["inputs"], "noise_seed": grain["inputs"]["noise_seed"] + _OTHER_GRAIN}}
        more["hd_last_steps"] = {"class_type": "SplitSigmasDenoise", "inputs": {"sigmas": steps, "denoise": denoise}}
        inputs |= {"noise": ["hd_grain", 0], "sigmas": ["hd_last_steps", 1]}
    return more, ["hd_develop", 0]


def _all_steps(graph: dict[str, Any], sigmas: list[Any]) -> list[Any]:
    """A picture that begins from another has only the last steps already."""
    node = graph[sigmas[0]]
    return node["inputs"]["sigmas"] if node["class_type"] == "SplitSigmasDenoise" else sigmas
