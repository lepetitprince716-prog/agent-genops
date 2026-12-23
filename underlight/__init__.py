import sys

from . import (
    addons,
    apart,
    beyond,
    canvas,
    cards,
    cast,
    change,
    circle,
    connect,
    desk,
    doctor,
    drawers,
    drawings,
    export,
    finish,
    grade,
    light,
    models,
    moving,
    packs,
    poster,
    setup,
    solid,
    stage,
    training,
    workshop,
)
from .hub import table

WEB_DIRECTORY = "./editor"

if "server" in sys.modules and not packs.on_trial():
    from .hub.http_door import open_door

    open_door(sys.modules["server"].PromptServer.instance)
    drawers.open_door(sys.modules["server"].PromptServer.instance)
    cast.open_door(sys.modules["server"].PromptServer.instance)
    light.open_door(sys.modules["server"].PromptServer.instance)
    poster.open_door(sys.modules["server"].PromptServer.instance)
    addons.open_door(sys.modules["server"].PromptServer.instance)
    packs.watch_start(sys.modules["server"].PromptServer.instance)


async def comfy_entrypoint():
    from .nodes import Nodes

    return Nodes()
