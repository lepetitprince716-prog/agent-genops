"""A picture whose words are disturbed in its first steps, so that it is laid out otherwise."""
from __future__ import annotations

from typing import Any

NAME = "varied"
NODE, PART = "UnderlightVariety", "variety"


def _drawing(graph: dict[str, Any]) -> str:
    """The part that reads the words while it draws."""
    return next(name for name, node in graph.items() if {"model", "positive"} <= node["inputs"].keys())


def put_on(graph: dict[str, Any], varied: dict[str, Any], seed: int) -> dict[str, Any]:
    drawing = _drawing(graph)
    inputs = graph[drawing]["inputs"]
    return {
        **graph,
        PART: {"class_type": NODE, "inputs": {"model": inputs["model"], "words": inputs["positive"], "strength": varied["strength"], "until": varied["until"], "seed": seed}},
        drawing: {**graph[drawing], "inputs": {**inputs, "model": [PART, 0], "positive": [PART, 1]}},
    }


def laid_out(recipe: dict[str, Any], graph: dict[str, Any]) -> dict[str, Any]:
    """It lies in the card of the part it stands before, and its dice are the seed of the picture."""
    draw = recipe.get("cards", {}).get("draw", {})
    if PART not in graph or not draw.get("inside"):
        return recipe
    drawing = _drawing({name: node for name, node in graph.items() if name != PART})
    inside = {name: {**its, "parts": [*its["parts"], PART]} if drawing in its["parts"] else its for name, its in draw["inside"].items()}
    return {
        **recipe, "steps": {**recipe["steps"], PART: f"part.{PART}"}, "bind": {**recipe["bind"], "seed": [*recipe["bind"]["seed"], f"{PART}.seed"]},
        "cards": {**recipe["cards"], "draw": {**draw, "parts": [*draw["parts"], PART], "inside": inside}},
    }
