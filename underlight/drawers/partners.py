from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..hub import Call
from ..models import as_comfy_names
from .hand import choices_of
from .library import Thing, library


@dataclass(frozen=True)
class Partners:
    """The core nodes that load a base model with what reads the words for it and what turns its result into pixels.

    `outputs` says where the model, the reader and the developer come out; one that nobody knows is None.
    """

    nodes: dict[str, dict[str, Any]]
    outputs: tuple[list[Any] | None, list[Any] | None, list[Any] | None]


def of(call: Call, base: Thing) -> Partners:
    if base.file.shelf == "checkpoints":
        return Partners({"base": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": base.file.name}}}, (["base", 0], ["base", 1], ["base", 2]))
    for card, choice in choices_of(library(call).family(base)):
        found = {node["class_type"]: node for node in as_comfy_names(call, choice.model, card.graph(choice, {})).values() if node["class_type"] in ("UNETLoader", "CLIPLoader", "VAELoader")}
        if len(found) == 3:
            nodes = {
                "base": {"class_type": "UNETLoader", "inputs": {**found["UNETLoader"]["inputs"], "unet_name": base.file.name}},
                "reader": {"class_type": "CLIPLoader", "inputs": dict(found["CLIPLoader"]["inputs"])}, "developer": {"class_type": "VAELoader", "inputs": dict(found["VAELoader"]["inputs"])},
            }
            return Partners(nodes, (["base", 0], ["reader", 0], ["developer", 0]))
    return Partners({"base": {"class_type": "UNETLoader", "inputs": {"unet_name": base.file.name, "weight_dtype": "default"}}}, (["base", 0], None, None))
