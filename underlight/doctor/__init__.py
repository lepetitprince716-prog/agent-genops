from typing import Any

from ..hub import jobs
from . import starting
from . import model_files
from . import computer, folders, last_run, packs
from . import last_end
from . import explaining, operations
from .around import Around
from .checks import Wrong, check
from .mending import Done, mends

jobs.ended.bring(last_end)

__all__ = ["Around", "check", "Wrong", "mends", "Done", "explaining", "open_door", "operations", "starting", "computer", "folders", "last_end", "last_run", "model_files", "packs"]


def open_door(_: Any) -> None:
    from . import at_work

    at_work.begin()
    last_end.tell_the_sheets()
