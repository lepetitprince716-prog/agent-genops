import sys

from . import bringing_back, checking, choosing, comparing, connecting, describing, keeping, on_the_page, running, standing, taking_out, trying, tuning, ways
from .trainers import installing


def nodes() -> list:
    from .nodes import nodes

    return nodes()


if "server" in sys.modules:
    import folder_paths

    from .door import open_door

    open_door(sys.modules["server"].PromptServer.instance, checking.Path(folder_paths.get_user_directory()) / "underlight" / "training")
