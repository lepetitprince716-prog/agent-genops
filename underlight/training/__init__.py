import sys

from . import checking, choosing, describing, running, standing
from .trainers import installing


if "server" in sys.modules:
    import folder_paths

    from .door import open_door

    open_door(sys.modules["server"].PromptServer.instance, checking.Path(folder_paths.get_user_directory()) / "underlight" / "training")
