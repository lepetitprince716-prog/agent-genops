from __future__ import annotations

import os
import threading
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from typing import Annotated, Any

from ..connect import disconnect_every
from ..hub import Answer, Call, Next, Repair, Trouble, operation, places, settings, texts
from ..machine import comfy_installs
from . import placing, start_file, starting

DOORS = ("page", "shell")


@operation(doors=DOORS, offline=True, far=False)
def list_comfyui(call: Call, folder: Annotated[str, "Look only here. Leave empty to search the computer, which takes up to 12 seconds."] = "") -> Answer:
    """Every ComfyUI on this computer: its folder, kind and version, whether it runs, whether Underlight is in it, and whether it is too old for Underlight."""
    if folder:
        return Answer({"comfyui": [_told(placing.comfyui_in(folder))]})
    found = []
    for install in filter(placing.has_program, comfy_installs()):
        try:
            found.append({**_told(placing.comfyui_in(install.folder)), "folder": install.folder, "kind": install.kind, "runs": bool(install.running_ports)})
        except Trouble:
            continue
    return Answer({"comfyui": found})


@operation(doors=DOORS, offline=True, writes=True)
def add_to_comfyui(
    call: Call,
    folder: Annotated[str, "The ComfyUI folder, as list_comfyui names it."],
    start_file_too: Annotated[bool, "Only for a portable ComfyUI that was unpacked for Underlight: also write Underlight.bat beside it."] = False,
    shortcut_in: Annotated[str, "With start_file_too: put a shortcut into this folder, usually the desktop."] = "",
    speaks: Annotated[str, "The person's language. The desk begins in it, unless they chose one there."] = "",
) -> Answer:
    """Put Underlight into a ComfyUI that is on this computer. Adds one folder under custom_nodes and changes nothing else. An older Underlight there is moved aside."""
    comfyui = placing.comfyui_in(folder)
    before = placing.put_in(comfyui)
    theirs = replace(call, places=_places(comfyui))
    if speaks and not settings.read(theirs).get("desk", {}).get("language"):
        settings.change(theirs, "desk", language=texts.nearest(speaks))
    made = []
    if start_file_too:
        made = start_file.write(comfyui, call.say("setup.shortcut.about"), Path(shortcut_in) if shortcut_in else None)
        start_file.note(theirs, made)
    return Answer({
        "folder": str(comfyui.pack), "older_one": str(before or ""), "close_first": _began_before(comfyui), "start_file": str(made[0]) if made else "", "then": call.say("setup.then.started", file=str(made[0])) if made else _restart(call, comfyui),
    })


@operation(doors=DOORS, offline=True, writes=True, asks=lambda call: {"folder": str(places.PACK)})
def remove_underlight(call: Call) -> Answer:
    """Take Underlight out of this ComfyUI: moves its folder aside, takes our entry out of the AI programs, and removes our shortcut. Pictures, sheets and models stay."""
    placing.only_when_closed(places.PACK, places.PACK.parent.parent)
    disconnect_every()
    # read now: afterwards the words are in the moved folder
    then = call.say("setup.then.removed")
    made = start_file.made(call)
    if Path.cwd().is_relative_to(places.PACK):
        os.chdir(places.PACK.parent)
    kept = placing.aside(places.PACK)
    for path in made:
        os.replace(path, kept / path.name) if path.drive == kept.drive else path.unlink()
    return Answer({
        "moved_to": str(kept), "pictures": str(call.places.output), "sheets": str(call.places.data),
        "models": str(call.places.comfy / "models"), "then": then,
    })


def _told(comfyui: placing.ComfyUI) -> dict[str, Any]:
    return {"folder": str(comfyui.root), "version": comfyui.version, "pack": str(comfyui.pack), "has_underlight": comfyui.pack.is_dir(), "too_old": placing.too_old(comfyui)}


def _restart(call: Call, comfyui: placing.ComfyUI) -> str:
    if (comfyui.pack / ".state" / "last_start.json").is_file():
        return call.say("setup.then.restart", address=f"{_address(comfyui)}/underlight/")
    return call.say("setup.then.restart_first_time")


def _address(comfyui: placing.ComfyUI) -> str:
    """Where it ran the last time. Another ComfyUI may sit on the usual port."""
    try:
        return places.read(comfyui.pack / ".state" / "last_start.json")["url"]
    except (OSError, ValueError, KeyError):
        return "http://127.0.0.1:8188"


def _began_before(comfyui: placing.ComfyUI) -> bool:
    """Whether this ComfyUI has run since before our files came, and so still works with others or none."""
    if find_spec("psutil") is None:
        return False
    began = starting.began_at(comfyui.nodes.parent)
    # A folder inside: Windows gives a name that comes back within seconds the age of the one before.
    return bool(began) and began < (comfyui.pack / "setup").stat().st_ctime


def _facts(call: Call) -> dict[str, Any]:
    _only_ours(call)
    return {}


@operation(writes=True, asks=_facts)
def restart_comfyui(call: Call) -> Answer:
    """Close ComfyUI and start it again, for example after a node pack was added. Works when Underlight started it; otherwise the person does it."""
    _only_ours(call)
    starting.start_again()
    _leave()
    return Answer({"restarting": True}, Next("open_desk", {}, call.say("setup.next.back_soon")))


@operation(writes=True, asks=_facts)
def close_comfyui(call: Call) -> Answer:
    """Close the ComfyUI that Underlight started. Gives the card's memory back."""
    _only_ours(call)
    _leave()
    return Answer({"closing": True}, Next("open_desk", {}, call.say("setup.next.open_again")))


def _only_ours(call: Call) -> None:
    if starting.ours() is None:
        raise Trouble("not_started_by_us", Repair("open_desk")) if call.door == "page" else Trouble("restart_by_hand")


def _leave() -> None:
    # The answer goes out first. Sheets are written in one step, so nothing is cut in half.
    threading.Timer(0.8, os._exit, (0,)).start()


def _places(comfyui: placing.ComfyUI) -> places.Places:
    code = comfyui.nodes.parent
    return places.Places(comfyui.pack, code, code / "user", code / "input", code / "output", {})
