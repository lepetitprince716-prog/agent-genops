"""What somebody hears who wants to be rid of Underlight: what lies where, how large it is, and what they press. Nothing here removes anything: `windows/away.ps1` does, after the person said yes in a window."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Annotated, Literal

from ..hub import Answer, Call, Next, Trouble, operation, operations, places, saving, settings, spelled, texts
from ..models import catalogue, told_size
from . import placing, start_file

_SECONDS = 4.0
_ENGINE = json.loads(Path(__file__).with_name("engine.json").read_text(encoding="utf-8"))
_MADE_BY_RUNNING = {"user", "temp", "__pycache__"}
_WITH_COMFYUI = {"configs", "vae_approx"}
"""Folders of models that hold files from the beginning."""
_ALL_IN = "_output_images_will_be_put_here"


@operation(doors=("chat", "shell"), offline=True, far=False)
def how_to_remove(call: Call, show: Annotated[Literal["", "everything", "pictures", "sheets", "models", "itself"], "Open the person's file manager with this folder marked. They press Delete. everything: a small window asks them, and does it all."] = "") -> Answer:
    """How the person takes Underlight away, what stays, and how large everything is. Nothing is removed by this."""
    until = time.monotonic() + _SECONDS
    lies = {"pictures": call.places.output / "underlight", "sheets": call.places.data, "models": call.places.comfy / "models", "itself": places.PACK}
    lies = {name: folder for name, folder in lies.items() if folder.is_dir()}

    def said(name: str) -> str:
        return call.say(f"setup.remove.{name}", folder=str(lies[name]), size=_size(lies[name], until))

    whole = made_by_us(call.places.comfy.parent)
    if show == "everything" and whole:
        done = _ask_the_person(whole, settings.language(call))
        return Answer({"asked": not done.returncode, "tell_the_person": done.stdout.decode("utf-8", "replace").strip()})
    if show:
        if show not in lies:
            raise Trouble("not_a_choice", argument="show", given=show, choices=", ".join(lies))
        opened = saving.show_marked(lies[show])
        return Answer({"opened": opened, show: said(show), "tell_the_person": call.say("setup.remove.marked", name=lies[show].name) if opened else call.say("setup.remove.no_window")})
    if whole and sys.platform == "win32":
        return Answer({
            "all_of_it": call.say("setup.remove.everything", folder=str(whole), size=_size(whole, until)),
            "only_a_part": [f"{name}: {said(name)} {spelled(call.door, 'how_to_remove', {'show': name})}" for name in ("pictures", "sheets", "models") if name in lies],
        }, Next("how_to_remove", {"show": "everything"}, call.say("setup.remove.by_window")))
    told = {
        "how": call.say("setup.remove.installer", button=texts.say(settings.language(call), "setup.take_out")) if sys.platform == "win32" else call.say("setup.remove.by_hand"),
        "what_lies_where": [f"{name}: {said(name)}" for name in lies],
        "stays": call.say("setup.remove.stays"),
    }
    if operations.takes("use_thing", "id"):
        told["only_one_picture"] = call.say("setup.remove.one", step=spelled(call.door, "use_thing", {"id": "...", "do": "put_away"}))
    return Answer({**told, "tell_the_person": call.say("setup.remove.theirs", step=spelled(call.door, "how_to_remove", {"show": "pictures"}))})


@operation(doors=("page",), offline=True)
def what_goes(call: Call, folder: Annotated[str, "The folder the installer made."]) -> Answer:
    """What the installer put there, for the window that asks: what goes into the recycle bin, and what somebody else laid in between and stays."""
    comfyui = placing.comfyui_in(folder)
    whole = comfyui.nodes.parents[2]
    others = strangers(comfyui)
    return Answer({
        "folder": str(whole), "size": _size(whole, time.monotonic() + 5 * _SECONDS), "goes": [str(path) for path in _without(whole, others)],
        "stays": [str(path.relative_to(whole)) for path in others], "pictures": len(_pictures(comfyui)),
        "trainings": len(list(comfyui.nodes.parent.glob("user/underlight/training/*/job.json"))), "pack": str(comfyui.pack) if comfyui.pack.is_dir() else "",
    })


@operation(doors=("page",), offline=True, writes=True)
def save_the_pictures(call: Call, folder: Annotated[str, "The folder the installer made."]) -> Answer:
    """Copy every picture of this ComfyUI into a new folder among the person's pictures."""
    comfyui = placing.comfyui_in(folder)
    pictures, home = _pictures(comfyui), saving.pictures_folder()
    home.mkdir(parents=True, exist_ok=True)
    needed = sum(path.stat().st_size for path in pictures)
    if shutil.disk_usage(home).free < needed + 50_000_000:
        raise Trouble("pictures_need_room", size=told_size(needed), folder=str(home))
    to = next(place for n in range(1, 1000) if not (place := home / f"Underlight{f' {n}' if n > 1 else ''}").exists())
    for path in pictures:
        target = to / path.relative_to(_output(comfyui))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return Answer({"to": str(to)})


def made_by_us(portable: Path) -> Path | None:
    """The folder our installer made around this ComfyUI. None when the ComfyUI was there before."""
    return portable.parent if portable.name == _ENGINE["folder"] and (portable.parent / "_setup" / "install.log").is_file() else None


def strangers(comfyui: placing.ComfyUI) -> list[Path]:
    """What somebody laid into the places where people lay things. ComfyUI and Underlight bring or make everything else."""
    code, portable, whole = comfyui.nodes.parents[:3]
    names = "|".join(re.escape(file["name"]) for file in catalogue()["files"].values())
    ours = re.compile(rf"(?:{names})(?:\.part|\.copy|(?:-\d+)?\.damaged\d*)?", re.I)
    found = [
        *_beside(whole, {_ENGINE["folder"], "_setup", start_file.NAME}), *_beside(portable, {*_ENGINE["came"]["portable"]}), *_beside(code, {*_ENGINE["came"]["ComfyUI"], *_MADE_BY_RUNNING}),
        *(path for path in _beside(comfyui.nodes, {"example_node.py.example", "websocket_image_save.py", "__pycache__"}) if not path.name.startswith(placing.FOLDER)),
        *_beside(code / "input", {"example.png", "underlight"}), *_beside(code / "user" / "default" / "workflows", set()),
    ]
    for kind in _beside(code / "models", _WITH_COMFYUI):
        found += [path for path in ([kind] if kind.is_file() else kind.rglob("*")) if path.is_file() and not path.name.startswith("put_") and not ours.fullmatch(path.name)]
    return sorted(found)


def _beside(folder: Path, known: set[str]) -> list[Path]:
    found = [path for path in folder.iterdir() if path.name not in known] if folder.is_dir() else []
    return [path for path in found if path.is_file() or any(one.is_file() for one in path.rglob("*"))]


def _without(folder: Path, others: list[Path]) -> list[Path]:
    """As few folders as possible that hold everything but these."""
    if not any(path.is_relative_to(folder) for path in others):
        return [folder]
    return [] if folder in others else [part for path in sorted(folder.iterdir()) for part in _without(path, others)]


def _output(comfyui: placing.ComfyUI) -> Path:
    return comfyui.nodes.parent / "output"


def _pictures(comfyui: placing.ComfyUI) -> list[Path]:
    return [path for path in _output(comfyui).rglob("*") if path.is_file() and path.name != _ALL_IN]


def _ask_the_person(whole: Path, language: str) -> subprocess.CompletedProcess:
    script = Path(__file__).with_name("windows") / "underlight.ps1"
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-RemoveAll", str(whole), "-Language", language],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=40, cwd=whole.anchor, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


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
