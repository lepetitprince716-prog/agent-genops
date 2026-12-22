import sys

from . import canvas, cards, connect, desk, doctor, models, setup, training
from .hub import table

WEB_DIRECTORY = "./editor"
NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

if "server" in sys.modules:
    from .hub.http_door import open_door

    open_door(sys.modules["server"].PromptServer.instance)
