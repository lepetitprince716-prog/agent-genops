import os

from comfy_api.latest import ComfyExtension
from nodes import NODE_CLASS_MAPPINGS

from . import apart, beyond, cards, cast, change, circle, dev, drawers, drawings, finish, grade, ink, light, moss, moving, poster, solid, stage, training, words, workshop


class Nodes(ComfyExtension):
    """Every node of the pack. One that another pack brought already is left to that pack."""

    async def on_load(self) -> None:
        workshop.ready()
        cards.ready()

    async def get_node_list(self) -> list:
        ours = (apart, beyond, cards, cast, change, circle, drawers, drawings, finish, grade, ink, light, moss, moving, poster, solid, stage, training, words, *([dev] if os.environ.get("UNDERLIGHT_DEV") else []))
        return [node for part in ours for node in part.nodes() if node.define_schema().node_id not in NODE_CLASS_MAPPINGS]
