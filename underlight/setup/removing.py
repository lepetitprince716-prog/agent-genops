"""What somebody hears who wants to be rid of Underlight: what lies where, how large it is, and what they press. Nothing here removes anything."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Annotated, Literal

from ..hub import Answer, Call, Trouble, operation, operations, places, saving, settings, spelled, texts
from ..models import told_size

_SECONDS = 4.0


@operation(doors=("chat", "shell"), offline=True, far=False)
def how_to_remove(call: Call, show: Annotated[Literal["", "pictures", "sheets", "models", "itself"], "Open the person's file manager with this folder marked. They press Delete."] = "") -> Answer:
    """How the person takes Underlight away, what stays, and how large everything is. Nothing is removed by this."""
    until = time.monotonic() + _SECONDS
    lies = {"pictures": call.places.output / "underlight", "sheets": call.places.data, "models": call.places.comfy / "models", "itself": places.PACK}
    lies = {name: folder for name, folder in lies.items() if folder.is_dir()}

    def said(name: str) -> str:
        return call.say(f"setup.remove.{name}", folder=str(lies[name]), size=_size(lies[name], until))

    if show:
        if show not in lies:
            raise Trouble("not_a_choice", argument="show", given=show, choices=", ".join(lies))
        opened = saving.show_marked(lies[show])
        return Answer({"opened": opened, show: said(show), "tell_the_person": call.say("setup.remove.marked", name=lies[show].name) if opened else call.say("setup.remove.no_window")})
    told = {
        "how": call.say("setup.remove.installer", button=texts.say(settings.language(call), "setup.take_out")) if sys.platform == "win32" else call.say("setup.remove.by_hand"),
        "what_lies_where": [f"{name}: {said(name)}" for name in lies],
        "stays": call.say("setup.remove.stays"),
    }
    if operations.takes("use_thing", "id"):
        told["only_one_picture"] = call.say("setup.remove.one", step=spelled(call.door, "use_thing", {"id": "...", "do": "put_away"}))
    return Answer({**told, "tell_the_person": call.say("setup.remove.theirs", step=spelled(call.door, "how_to_remove", {"show": "pictures"}))})


def _size(folder: Path, until: float) -> str:
    """Large folders are counted for as long as nobody minds waiting."""
    total, waiting = 0, [str(folder)]
    while waiting:
        if time.monotonic() > until:
            return f"> {told_size(total)}"
        try:
            with os.scandir(waiting.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        waiting.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return told_size(total)
