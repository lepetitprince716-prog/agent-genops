"""What somebody hears who wants to be rid of Underlight: what lies where, how large it is, and what they press. Nothing here removes anything."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from ..hub import Answer, Call, operation, operations, places, settings, spelled, texts
from ..models import told_size

_SECONDS = 4.0


@operation(doors=("chat", "shell"), offline=True)
def how_to_remove(call: Call) -> Answer:
    """How the person takes Underlight away, what stays, and how large everything is. Nothing is removed by this."""
    until = time.monotonic() + _SECONDS
    lies = {"itself": places.PACK, "sheets": call.places.data, "pictures": call.places.output / "underlight", "models": call.places.comfy / "models"}
    told = {
        "how": call.say("setup.remove.installer", folder=str(places.PACK), button=texts.say(settings.language(call), "setup.take_out")) if sys.platform == "win32" else call.say("setup.remove.by_hand", folder=str(places.PACK)),
        "what_lies_where": [call.say(f"setup.remove.{name}", folder=str(folder), size=_size(folder, until)) for name, folder in lies.items() if folder.is_dir()],
        "stays": call.say("setup.remove.stays"),
    }
    if operations.takes("use_thing", "id"):
        told["only_one_picture"] = call.say("setup.remove.one", step=spelled(call.door, "use_thing", {"id": "...", "do": "put_away"}))
    return Answer({**told, "tell_the_person": call.say("setup.remove.theirs")})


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
