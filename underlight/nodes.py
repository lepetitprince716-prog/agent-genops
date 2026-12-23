from comfy_api.latest import ComfyExtension
from nodes import NODE_CLASS_MAPPINGS

from . import cards, circle, drawers, drawings, light, moss, poster, training


class Nodes(ComfyExtension):
    """Every node of the pack. One that another pack brought already is left to that pack."""

    async def on_load(self) -> None:
        cards.ready()

    async def get_node_list(self) -> list:
        return [node for part in (cards, circle, drawers, drawings, light, moss, poster, training) for node in part.nodes() if node.define_schema().node_id not in NODE_CLASS_MAPPINGS]
