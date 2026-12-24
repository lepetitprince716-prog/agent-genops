from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import unquote

from ...hub import Answer, Call, Next, Repair, Trouble, operation, settings, tasks
from ...models import told_size
from ..files import write, write_json
from . import about, borrow, branches, download_bytes, environment, home, is_installed, lent, pins, python_for, python_of, site, trainers_to_fetch, wanted, wheels
from .fetching import Fetching

_LONGEST_INSIDE = 145
_LONGEST_PATH = 259
_TRIES = 3
_OWN = "underlight-trainers"
_ARRIVING = "arriving"
"""Below the folder of all trainers: what is only needed until the trainer is put together."""


def _asks(call: Call, name: str, folder: str = "") -> dict[str, Any] | None:
    if is_installed(call, name) or _fetching(name):
        return None
    pin, root = wanted(name), _root(call, folder)
    # What somebody else put there would run with the first installation.
    there = root != home(call) and any((root / part).exists() for part in (f"{name}/env", "python"))
    kind = "files" if "source" not in pin else "there" if there else "program"
    return {"name": name, "what": {"text": f"training.fetch.{kind}", "name": name}, "download": told_size(download_bytes(call, pin)), "disk": told_size(_disk_bytes(pin)), "folder": str(root), "licence": pin.get("licence") or about.everyone()[name].licence}


@operation(writes=True, asks=_asks)
def get_trainer(
    call: Call,
    name: Annotated[str, "As named by train_ways, or by the answer that sent you here."],
    folder: Annotated[str, "Where trainers live. Leave empty for the usual place. A short path on a roomy disk is best."] = "",
) -> Answer:
    """Fetch a trainer into a Python folder of its own, apart from ComfyUI. The person is asked first and sees the size."""
    pin = wanted(name)
    if is_installed(call, name):
        return Answer({"name": name, "installed": True})
    running = _fetching(name)
    if running is None:
        root = _place_for(call, folder, pin)
        running = tasks.start(call, "training_trainer", lambda progress: _install(call, root, name, pin, progress), total=download_bytes(call, pin), name=name)
    return Answer({"name": name, "task": running.id}, Next("wait", {"id": running.id}, call.say("training.next.fetching")))


@operation(doors=("page", "shell"), writes=True, asks=lambda call, name: {"name": name, "folder": str(home(call) / name)})
def remove_trainer(call: Call, name: Annotated[str, "As named by train_ways."]) -> Answer:
    """Put a trainer into the recycle bin. Trainings and finished styles stay."""
    wanted(name)
    folder, ours = home(call) / name, _is_ours(call, home(call))
    if _fetching(name):
        raise Trouble("training_trainer_busy", name=name)
    if folder.is_dir() and (ours or is_installed(call, name)):
        _to_bin(folder)
    if ours and not any(is_installed(call, other) for other in trainers_to_fetch()):
        for shared in ("cache", "python", "uv", _ARRIVING):
            if (home(call) / shared).is_dir():
                _to_bin(home(call) / shared)
    return Answer({"name": name, "installed": False})


def _fetching(name: str) -> tasks.Task | None:
    return next((task for task in tasks.recent("training_trainer") if task.state == "running" and task.facts["name"] == name), None)


def _disk_bytes(pin: dict[str, Any]) -> int:
    return sum(file["bytes"] for file in pin["files"]) + pin.get("disk_bytes", 0)


def _gigabytes(size: int) -> str:
    return f"{size / 1e9:.1f}"


def _root(call: Call, folder: str) -> Path:
    """Always a folder of our own: what lies in the chosen one is the person's, whatever it is called."""
    if not folder or Path(folder) == home(call):
        return home(call)
    return Path(folder) if Path(folder).name == _OWN else Path(folder) / _OWN


def _is_ours(call: Call, root: Path) -> bool:
    """Whether everything in it is. A folder that was chosen for an earlier version may hold the person's own beside it."""
    return root.name == _OWN or root == call.places.data / "trainers"


def _place_for(call: Call, folder: str, pin: dict[str, Any]) -> Path:
    if folder and not Path(folder).is_absolute():
        raise Trouble("training_no_folder", given=folder)
    root = _root(call, folder)
    if os.name == "nt" and "source" in pin and len(str(root)) + _LONGEST_INSIDE > _LONGEST_PATH:
        raise Trouble("training_path_too_long", length=len(str(root)), most=_LONGEST_PATH - _LONGEST_INSIDE)
    above = next(parent for parent in (root, *root.parents) if parent.exists())
    if shutil.disk_usage(above).free < (needs := _disk_bytes(pin) + download_bytes(call, pin) + int(2e9)):
        raise Trouble("training_disk_full", needs=_gigabytes(needs))
    root.mkdir(parents=True, exist_ok=True)
    if folder:
        settings.change(call, "training", trainers_folder=str(root))
    return root


def _install(call: Call, root: Path, name: str, pin: dict[str, Any], progress: tasks.Progress) -> dict[str, Any]:
    folder, arriving = root / name, root / _ARRIVING
    fetching = Fetching(call, name, progress)
    if "source" in pin:
        fetching.source(pin["source"], arriving / f"{name}.zip", folder / "source")
    for file in pin["files"]:
        fetching.file(file, folder / file["to"])
    if "source" in pin:
        _make_python(call, root, folder, pin, fetching)
    for name_of_branch, snapshot in branches(pin).items():
        write(folder / name_of_branch, snapshot)
    write_json(folder / "installed.json", {"name": name, "version": pin["version"]})
    return {"name": name, "folder": str(folder)}


def _make_python(call: Call, root: Path, folder: Path, pin: dict[str, Any], fetching: Fetching) -> None:
    python, arriving = python_for(pin), root / _ARRIVING
    uv = _uv(root, fetching)
    release, file = (unquote(part) for part in python["url"].split("/")[-2:])
    fetching.file(python, arriving / "python" / release / file)
    have = lent(call, pin)
    missing = {file: wheel for file, wheel in wheels(pin).items() if file not in have}
    for file, wheel in missing.items():
        fetching.file(wheel, arriving / "wheels" / file)
    for one in pin.get("beside", ()):
        fetching.source(one, arriving / f"{one['name']}.zip", folder / "beside" / one["name"], one["inside"])
    fetching.all_here()
    if not python_of(folder).exists():
        _run(folder, [str(uv), "venv", "--no-project", "--python", python["version"], "--managed-python", str(folder / "env")], fetching.progress.ask)
    for file, packages in have.items():
        fetching.progress.ask()
        borrow(packages, site(folder), file)
    if missing:
        _unpack(uv, folder, arriving / "wheels", _listed(missing, arriving), fetching.progress.ask)
    _lead_to(folder, pin)
    _run(folder, [str(python_of(folder)), "-c", "import torch, safetensors, transformers"], fetching.progress.ask)
    if _is_ours(call, root):
        shutil.rmtree(arriving, ignore_errors=True)


def _unpack(uv: Path, folder: Path, there: Path, packages: Path, tick: Any) -> None:
    words = [str(uv), "pip", "install", "--no-config", "--offline", "--no-index", "--find-links", str(there), "--python", str(python_of(folder)), "--require-hashes", "--no-deps", "--only-binary", ":all:", "-r", str(packages)]
    for attempt in range(_TRIES):
        try:
            return _run(folder, words, tick)
        except Trouble:
            # A virus scanner may hold a fresh file while it is renamed.
            if attempt == _TRIES - 1:
                raise
            time.sleep(3)


def _listed(missing: dict[str, Any], arriving: Path) -> Path:
    """The list for uv, with only what has to be unpacked."""
    lines = ("{}=={}".format(*file.split("-")) + f" --hash=sha256:{wheel['sha256']}\n" for file, wheel in missing.items())
    write(arriving / "packages.txt", "".join(lines))
    return arriving / "packages.txt"


def _lead_to(folder: Path, pin: dict[str, Any]) -> None:
    """Python finds the trainer's own package, and those nobody made a wheel of, where they were unpacked."""
    ways = [folder / "source" / one for one in pin.get("paths", ())]
    for one in pin.get("beside", ()):
        ways.append((folder / "beside" / one["name"] / one["inside"]).parent)
        write(site(folder) / f"{one['name'].replace('-', '_')}-{one['version']}.dist-info" / "METADATA", f"Metadata-Version: 2.1\nName: {one['name']}\nVersion: {one['version']}\n")
    if ways:
        write(site(folder) / "trainer.pth", "".join(f"{os.path.relpath(way, site(folder))}\n" for way in ways))


def _uv(root: Path, fetching: Fetching) -> Path:
    pin, uv = pins()["uv"], root / "uv" / "uv.exe"
    packed = root / _ARRIVING / "uv.whl"
    if uv.exists() and hashlib.sha256(uv.read_bytes()).hexdigest() == pin["program"]:
        fetching.past += pin["bytes"]
        return uv
    fetching.file(pin, packed)
    uv.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(packed) as opened, open(uv.with_suffix(".new"), "wb") as out:
        shutil.copyfileobj(opened.open(pin["inside"]), out)
    uv.with_suffix(".new").replace(uv)
    return uv


def _run(folder: Path, words: list[str], tick: Any) -> None:
    root = folder.parent
    known = environment(UV_CACHE_DIR=str(root / "cache"), UV_PYTHON_INSTALL_DIR=str(root / "python"), UV_PYTHON_INSTALL_MIRROR=(root / _ARRIVING / "python").as_uri(), UV_PYTHON_INSTALL_BIN="0", UV_PYTHON_INSTALL_REGISTRY="0", UV_NO_PROGRESS="1", HF_HUB_OFFLINE="1")
    process = subprocess.Popen(words, cwd=root, env=known, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    said: list[str] = []
    reader = threading.Thread(target=lambda: said.extend(process.stdout), daemon=True)
    reader.start()
    try:
        while process.poll() is None:
            tick()
            time.sleep(2)
    finally:
        if process.poll() is None:
            process.kill()
    reader.join(5)
    with open(root / "install.log", "a", encoding="utf-8") as log:
        log.writelines(said)
    if process.returncode:
        raise Trouble("training_install_failed", Repair("get_trainer", {"name": folder.name}), detail=" ".join(line.strip() for line in said[-4:])[:400])


def _to_bin(path: Path) -> None:
    if os.name != "nt":
        raise Trouble("training_no_bin", folder=str(path))
    import ctypes
    from ctypes import wintypes

    # The bin takes no path that is longer. Only copies of licences inside a package ever are.
    for folder, _, files in os.walk(f"\\\\?\\{path}"):
        for name in files:
            if ".dist-info" in folder and len(folder) + len(name) - 3 > _LONGEST_PATH:
                os.remove(os.path.join(folder, name))

    class Move(ctypes.Structure):
        _fields_ = [("window", wintypes.HWND), ("what", wintypes.UINT), ("source", wintypes.LPCWSTR), ("target", wintypes.LPCWSTR), ("flags", ctypes.c_uint16),
                    ("aborted", wintypes.BOOL), ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]

    delete, allow_undo, no_questions, silent, no_error_window = 3, 0x40, 0x10, 0x4, 0x400
    move = Move(None, delete, str(path) + "\0", None, allow_undo | no_questions | silent | no_error_window, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(move)) or path.exists():
        raise Trouble("training_no_bin", folder=str(path))
