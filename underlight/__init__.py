import logging
import os
import sys
from importlib import import_module
from pathlib import Path

HERE = Path(__file__).resolve().parent
_WITH_OPERATIONS = (
    "addons", "apart", "beyond", "canvas", "cards", "cast", "change", "circle", "connect", "desk", "doctor", "drawers", "drawings", "export", "finish", "grade", "light", "models", "moving",
    "packs", "poster", "setup", "solid", "stage", "training", "workshop",
)


def _another() -> str:
    """Why this folder leaves the desk to another one of ours: the whole pack beside a piece of it, or whichever came first."""
    if (HERE / "piece.json").is_file():
        for beside in HERE.parent.glob("*/pyproject.toml"):
            if beside.parent != HERE and not beside.parent.name.endswith(".disabled") and 'name = "underlight-sketchiii"' in beside.read_text(encoding="utf-8", errors="replace"):
                return f"{beside.parent.name} holds the whole pack"
    if any(getattr(route, "path", "") == "/underlight/" for route in sys.modules["server"].PromptServer.instance.routes):
        return "another Underlight has opened the desk already"
    return ""


stands_aside = _another() if "server" in sys.modules else ""
if stands_aside:
    logging.getLogger("underlight").warning("Underlight in %s only adds nodes that are missing: %s", HERE.name, stands_aside)
else:
    parts = [import_module(f".{name}", __name__) for name in _WITH_OPERATIONS if (HERE / name).is_dir()]
    if (HERE / "editor").is_dir():
        WEB_DIRECTORY = "./editor"
    if parts and "server" in sys.modules and not os.environ.get("UNDERLIGHT_TRY"):
        from .hub import http_door

        for part in (http_door, *parts):
            if hasattr(part, "open_door"):
                part.open_door(sys.modules["server"].PromptServer.instance)


async def comfy_entrypoint():
    from .nodes import Nodes

    return Nodes()
