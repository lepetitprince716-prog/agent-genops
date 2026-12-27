"""A picture that begins from others instead of from blank paper: one draft of a wall drawn large, or a new wall between two or three."""
from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from ..hub import Call, path_of, sheets

if TYPE_CHECKING:
    from .wearing import Graph

NAME = "begins"
_BETWEEN = 96
_SOME_STEPS = "KSamplerAdvanced"
_BLANK = ("EmptyLatentImage", "EmptySD3LatentImage", "EmptyFlux2LatentImage")


def of(call: Call, paper: sheets.Sheet, version: sheets.Version, numbers: Iterable[int], denoise: float) -> dict[str, Any]:
    """`denoise` says how far the new picture goes from them: 0.3 stays close, 1 forgets them."""
    numbers = [*dict.fromkeys(numbers)]
    files = [f"{path_of(call, paper.id, version.id, number).relative_to(call.places.output.resolve()).as_posix()} [output]" for number in numbers]
    return {"version": version.id, "numbers": numbers, "files": files, "denoise": denoise}


def laid_out(recipe: dict[str, Any], graph: Graph) -> dict[str, Any]:
    """The old picture gets a card of its own, and what opens and develops pictures goes there with it: left where it was, the last card would feed the first."""
    draw = recipe.get("cards", {}).get("draw", {})
    if "begun" not in graph or not draw.get("inside"):
        return recipe
    paper, developer = recipe["bind"]["width"][0].split(".")[0], "developer"
    inside = {name: {**card, "parts": [part for part in card["parts"] if part not in (paper, developer)]} for name, card in draw["inside"].items()}
    first = next(iter(inside.values()))
    under = max(card["at"][1] + card["size"][1] for card in inside.values() if card["at"][0] == first["at"][0]) + _BETWEEN
    start = {"title": "card.start", "parts": ["before", paper, developer, "begun"], "at": [first["at"][0], under], "size": first["size"], "names": {"IMAGE": "before", "MASK": "unused", "begun.LATENT": "start", "VAE": "vae"}}
    steps = {**recipe["steps"], "before": "part.before", paper: "part.larger", "begun": "part.begun", "last_steps": "part.last_steps"}
    renamed = {f"{name}.seed": f"{name}.noise_seed" for name, node in graph.items() if node["class_type"] == _SOME_STEPS}
    bind = {name: [renamed.get(place, place) for place in places] for name, places in recipe["bind"].items()}
    return {**recipe, "bind": bind, "steps": steps, "cards": {**recipe["cards"], "draw": {**draw, "parts": [*draw["parts"], *(part for part in ("before", "begun", "last_steps") if part in graph)], "inside": {"start": start, **inside}}}}


def with_its_last_steps(node: Graph, denoise: float) -> Graph:
    """The end of the usual way. A `KSampler` with a denoise below 1 takes all its steps in what is left, and a turbo model grows harsh by that."""
    inputs = {name: value for name, value in node["inputs"].items() if name not in ("denoise", "seed")}
    steps = inputs["steps"]
    rest = {"add_noise": "enable", "noise_seed": node["inputs"].get("seed", inputs.get("noise_seed")), "start_at_step": steps - max(round(steps * denoise), 1), "end_at_step": 10000, "return_with_leftover_noise": "disable"}
    return {**node, "class_type": _SOME_STEPS, "inputs": {**inputs, **rest}}


def put_on(graph: Graph, begins: dict[str, Any]) -> Graph:
    """The graph with the pictures where its blank paper was. The paper keeps its name and its size, so whoever turns the size still finds it."""
    graph = {name: {**node, "inputs": dict(node["inputs"])} for name, node in graph.items()}
    files, denoise = begins["files"], begins["denoise"]
    if drafts := [node for node in graph.values() if node["class_type"] == "UnderlightDrafts"]:
        drafts[0]["inputs"] |= {"begins": "\n".join(files), "denoise": denoise}
        return graph
    paper = next(name for name, node in graph.items() if node["class_type"] in _BLANK)
    developer = next(name for name, node in graph.items() if node["class_type"] == "VAELoader")
    size = {side: graph[paper]["inputs"][side] for side in ("width", "height")}
    for name, node in graph.items():
        if [paper, 0] not in node["inputs"].values():
            continue
        node["inputs"] = {port: ["begun", 0] if value == [paper, 0] else value for port, value in node["inputs"].items()}
        if node["class_type"] == "KSampler":
            graph[name] = with_its_last_steps(node, denoise)
        else:
            graph["last_steps"] = {"class_type": "SplitSigmasDenoise", "inputs": {"sigmas": node["inputs"]["sigmas"], "denoise": denoise}}
            node["inputs"]["sigmas"] = ["last_steps", 1]
            break
    return graph | {
        "before": {"class_type": "LoadImage", "inputs": {"image": files[0]}},
        paper: {"class_type": "ImageScale", "inputs": {"image": ["before", 0], "upscale_method": "lanczos", **size, "crop": "center"}},
        "begun": {"class_type": "VAEEncode", "inputs": {"pixels": [paper, 0], "vae": [developer, 0]}},
    }
