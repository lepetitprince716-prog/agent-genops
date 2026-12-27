import os
from importlib import import_module

from comfy_api.latest import ComfyExtension
from nodes import NODE_CLASS_MAPPINGS

from . import HERE, stands_aside, whole

_WITH_NODES = (
    "apart", "beyond", "cards", "cast", "change", "circle", "drawers", "drawings", "finish", "grade", "ink", "light", "moss", "moving", "poster", "solid", "stage", "training", "words",
    *(["dev"] if os.environ.get("UNDERLIGHT_DEV") else []),
)


class Nodes(ComfyExtension):
    """Every node of the parts that are here. One that another pack brought already is left to that pack."""

    async def on_load(self) -> None:
        if not stands_aside:
            for name in ("workshop", "cards"):
                if (HERE / name).is_dir():
                    import_module(f".{name}", __package__).ready()

    async def get_node_list(self) -> list:
        if whole:
            return []
        parts = [import_module(f".{name}", __package__) for name in _WITH_NODES if (HERE / name).is_dir()]
        return [node for part in parts for node in part.nodes() if node.define_schema().node_id not in NODE_CLASS_MAPPINGS]
