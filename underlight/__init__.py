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


def _whole_beside() -> str:
    """The folder of the whole pack beside this piece of it. Its nodes may be newer, so the piece brings none."""
    if (HERE / "piece.json").is_file():
        for beside in HERE.parent.glob("*/pyproject.toml"):
            if beside.parent != HERE and not beside.parent.name.endswith(".disabled") and 'name = "underlight-sketchiii"' in beside.read_text(encoding="utf-8", errors="replace"):
                return beside.parent.name
    return ""


def _opened_already() -> str:
    if any(resource.canonical == "/underlight/" for resource in sys.modules["server"].PromptServer.instance.app.router.resources()):
        return "another Underlight has opened the desk already"
    return ""


whole = _whole_beside() if "server" in sys.modules else ""
stands_aside = whole or (_opened_already() if "server" in sys.modules else "")
if whole:
    logging.getLogger("underlight").warning("Underlight in %s stays asleep: %s holds the whole pack", HERE.name, whole)
elif stands_aside:
    logging.getLogger("underlight").warning("Underlight in %s only adds nodes that are missing: %s", HERE.name, stands_aside)
else:
    parts = [import_module(f".{name}", __name__) for name in _WITH_OPERATIONS if (HERE / name).is_dir()]
    if parts:
        from .hub import operations

        operations.all_loaded()
    if (HERE / "editor").is_dir():
        WEB_DIRECTORY = "./editor"
    if parts and "server" in sys.modules and not os.environ.get("UNDERLIGHT_TRY"):
        from .hub import http_door

        with http_door.beside(sys.modules["server"].PromptServer.instance) as server:
            for part in (http_door, *parts):
                if hasattr(part, "open_door"):
                    part.open_door(server)


async def comfy_entrypoint():
    from .nodes import Nodes

    return Nodes()
