from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Annotated, Any

from ...hub import Answer, Call, Next, Repair, Trouble, operation, settings, tasks
from ..files import write_json
from . import HERE, environment, home, is_installed, pins, python_of, wanted
from .fetching import fetch, fetch_source

_LONGEST_INSIDE = 145
_LONGEST_PATH = 259
_TRIES = 3


def _asks(call: Call, name: str, folder: str = "") -> dict[str, Any] | None:
    if is_installed(call, name) or _fetching(name):
        return None
    pin = wanted(name)
    return {"name": name, "download": _gigabytes(_download_bytes(pin)), "disk": _gigabytes(_disk_bytes(pin)), "folder": folder or str(home(call)), "licence": pin["licence"]}


@operation(writes=True, asks=_asks)
def get_trainer(
    call: Call,
    name: Annotated[str, "sd-scripts, moss-thin-core or describer, as named by the answer that sent you here."],
    folder: Annotated[str, "Where trainers live. Leave empty for the usual place. A short path on a roomy disk is best."] = "",
) -> Answer:
    """Fetch a trainer into a Python folder of its own, apart from ComfyUI. The person is asked first and sees the size."""
    pin = wanted(name)
    if is_installed(call, name):
        return Answer({"name": name, "installed": True})
    running = _fetching(name)
    if running is None:
        root = _place_for(call, folder, pin)
        running = tasks.start(call, "training_trainer", lambda progress: _install(root, name, pin, progress), total=_download_bytes(pin), name=name)
    return Answer({"name": name, "task": running.id}, Next("wait", {"id": running.id}, call.say("training.next.fetching")))


@operation(doors=("page", "shell"), writes=True, asks=lambda call, name: {"name": name, "folder": str(home(call) / name)})
def remove_trainer(call: Call, name: Annotated[str, "sd-scripts, moss-thin-core or describer."]) -> Answer:
    """Put a trainer into the recycle bin. Trainings and finished styles stay."""
    wanted(name)
    folder = home(call) / name
    if _fetching(name):
        raise Trouble("training_trainer_busy", name=name)
    if folder.is_dir():
        _to_bin(folder)
    if not any(is_installed(call, other) for other in pins()["trainers"]):
        for shared in ("cache", "python"):
            if (home(call) / shared).is_dir():
                _to_bin(home(call) / shared)
    return Answer({"name": name, "installed": False})


def _fetching(name: str) -> tasks.Task | None:
    return next((task for task in tasks.recent("training_trainer") if task.state == "running" and task.facts["name"] == name), None)


def _download_bytes(pin: dict[str, Any]) -> int:
    return sum(file["bytes"] for file in pin["files"]) + pin.get("packages_bytes", 0) + pin.get("source", {}).get("bytes", 0)


def _disk_bytes(pin: dict[str, Any]) -> int:
    return sum(file["bytes"] for file in pin["files"]) + pin.get("disk_bytes", 0)


def _gigabytes(size: int) -> str:
    return f"{size / 1e9:.1f}"


def _place_for(call: Call, folder: str, pin: dict[str, Any]) -> Path:
    if folder and not Path(folder).is_absolute():
        raise Trouble("training_no_folder", given=folder)
    root = Path(folder) if folder else home(call)
    if os.name == "nt" and "source" in pin and len(str(root)) + _LONGEST_INSIDE > _LONGEST_PATH:
        raise Trouble("training_path_too_long", length=len(str(root)), most=_LONGEST_PATH - _LONGEST_INSIDE)
    above = next(parent for parent in (root, *root.parents) if parent.exists())
    if shutil.disk_usage(above).free < _disk_bytes(pin) + 2e9:
        raise Trouble("training_disk_full", needs=_gigabytes(_disk_bytes(pin) + int(2e9)))
    root.mkdir(parents=True, exist_ok=True)
    if folder:
        settings.change(call, "training", trainers_folder=str(root))
    return root


def _install(root: Path, name: str, pin: dict[str, Any], progress: tasks.Progress) -> dict[str, Any]:
    folder, before = root / name, 0
    for file in pin["files"]:
        fetch(file["url"], folder / file["to"], file["bytes"], file["sha256"], lambda have: progress.at(before + have))
        before += file["bytes"]
    if "source" in pin:
        fetch_source(pin["source"]["url"], folder / "source", pin["source"]["digest"])
        before += pin["source"]["bytes"]
        progress.at(before)
        _make_python(root, folder, pin, lambda share: progress.at(before + share * pin["packages_bytes"]))
    write_json(folder / "installed.json", {"name": name, "version": pin["version"]})
    return {"name": name, "folder": str(folder)}


def _make_python(root: Path, folder: Path, pin: dict[str, Any], at: Any) -> None:
    uv = _uv(root)
    began = _size(root / "cache")
    share = lambda: at(min(0.99, max(0, _size(root / "cache") - began) / max(1, pin["disk_bytes"])))
    if not python_of(folder).exists():
        _run(folder, [str(uv), "venv", "--no-project", "--python", pins()["python"], "--managed-python", str(folder / "env")], share)
    indexes = [word for place in pins()["indexes"] for word in ("--index", place)]
    words = [str(uv), "pip", "install", "--no-config", "--python", str(python_of(folder)), "--require-hashes", "--no-deps", "--only-binary", ":all:", "--index-strategy", "unsafe-best-match", *indexes, "-r", str(HERE / pin["packages"])]
    for attempt in range(_TRIES):
        try:
            _run(folder, words, share)
            break
        except Trouble:
            # A virus scanner may hold a fresh file while it is renamed. What was fetched stays, so trying again is quick.
            if attempt == _TRIES - 1:
                raise
            time.sleep(3)
    _run(folder, [str(python_of(folder)), "-c", "import torch, safetensors, transformers"], share)


def _uv(root: Path) -> Path:
    uv = root / "uv" / ("uv.exe" if os.name == "nt" else "uv")
    if not uv.exists():
        pin = pins()["uv"]
        packed = root / "uv" / "uv.zip"
        fetch(pin["url"], packed, pin["bytes"], pin["sha256"], lambda have: None)
        with zipfile.ZipFile(packed) as opened:
            opened.extract("uv.exe", uv.parent)
    return uv


def _run(folder: Path, words: list[str], tick: Any) -> None:
    root = folder.parent
    known = environment(UV_CACHE_DIR=str(root / "cache"), UV_PYTHON_INSTALL_DIR=str(root / "python"), UV_PYTHON_INSTALL_BIN="0", UV_PYTHON_INSTALL_REGISTRY="0", UV_NO_PROGRESS="1", HF_HUB_OFFLINE="1")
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


def _size(folder: Path) -> int:
    total = 0
    for base, _, names in os.walk(folder):
        for name in names:
            try:
                total += os.stat(os.path.join(base, name)).st_size
            except OSError:
                pass
    return total


def _to_bin(path: Path) -> None:
    if os.name != "nt":
        raise Trouble("training_no_bin", folder=str(path))
    import ctypes
    from ctypes import wintypes

    class Move(ctypes.Structure):
        _fields_ = [("window", wintypes.HWND), ("what", wintypes.UINT), ("source", wintypes.LPCWSTR), ("target", wintypes.LPCWSTR), ("flags", ctypes.c_uint16),
                    ("aborted", wintypes.BOOL), ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]

    delete, allow_undo, no_questions, silent, no_error_window = 3, 0x40, 0x10, 0x4, 0x400
    move = Move(None, delete, str(path) + "\0", None, allow_undo | no_questions | silent | no_error_window, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(move)) or path.exists():
        raise Trouble("training_no_bin", folder=str(path))
