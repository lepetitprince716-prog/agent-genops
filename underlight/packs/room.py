"""The fitting room: a second ComfyUI that lives for a few seconds, with folders of its own and the set to be tried."""
from __future__ import annotations

import json
import os
import random
import re
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..hub import Call, Trouble, places
from ..hub.comfy import Comfy
from . import at_start

LONGEST_START = 300
# Of the person's own start only what changes the page or how a picture comes out. Ports, folders and other programs' switches stay behind.
_KEPT = {"--front-end-version": 1, "--front-end-root": 1}
_KEPT_ON_CARD = {
    "--lowvram": 0, "--novram": 0, "--highvram": 0, "--normalvram": 0, "--gpu-only": 0, "--disable-dynamic-vram": 0, "--reserve-vram": 1, "--force-fp16": 0, "--force-fp32": 0,
    "--fp8_e4m3fn-unet": 0, "--fp16-unet": 0, "--bf16-unet": 0, "--fp16-vae": 0, "--fp32-vae": 0, "--bf16-vae": 0, "--use-pytorch-cross-attention": 0, "--disable-xformers": 0, "--cuda-device": 1,
}
_FAILED = re.compile(r"Cannot import (?P<path>.+?) module for custom nodes: (?P<said>.*)|Error while calling comfy_entrypoint in (?P<path2>.+?): (?P<said2>.*)")

_COLOUR = re.compile(r"\x1b\[\d*m")


@dataclass
class Room:
    comfy: Comfy
    folder: Path
    seconds: float
    process: subprocess.Popen
    failed: dict[str, str] = field(default_factory=dict)
    """What ComfyUI said about each pack it could not load, by the pack's folder name."""

    def nodes(self) -> dict[str, Any]:
        return self.comfy.get("/object_info", timeout=60)

    @property
    def lives(self) -> bool:
        return self.process.poll() is None


class DoesNotStart(Exception):
    def __init__(self, said: str) -> None:
        super().__init__(said)
        self.said = said


@contextmanager
def opened(call: Call, home: Path, chosen: dict[str, Any], name: str, on_card: bool = False, waiting: Callable[[float], None] = lambda seconds: None) -> Iterator[Room]:
    last = places.last_start()
    if last is None:
        raise Trouble("never_started")
    folder = home / "trial" / name
    for part in ("models", "input", "output", "temp", "user", "custom_nodes"):
        (folder / part).mkdir(parents=True, exist_ok=True)
    port = free_port()
    plan = folder / "plan.json"
    plan.write_text(json.dumps({"home": str(home), "parent": os.getpid(), "set": chosen}, ensure_ascii=False), encoding="utf-8")
    (folder / "folders.yaml").write_text(json.dumps({"here": _folders(call, home)}, ensure_ascii=False), encoding="utf-8")
    log = folder / "log.txt"
    began = time.monotonic()
    with log.open("wb") as sink:
        process = subprocess.Popen(
            _command(last, folder, port, on_card), cwd=last.folder, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT, env=_surroundings(plan, on_card),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        comfy = Comfy(f"http://127.0.0.1:{port}")
        while not comfy.answers():
            spent = time.monotonic() - began
            waiting(spent)
            if process.poll() is not None or spent > LONGEST_START:
                raise DoesNotStart(last_words(log, process.poll()))
            time.sleep(0.3)
        yield Room(comfy, folder, round(time.monotonic() - began, 1), process, _failures(log))
    finally:
        _end(process)


def _folders(call: Call, home: Path) -> dict[str, str]:
    """The person's models and packs, by name. The room's own folders stay the default, so what a pack downloads or creates lands there."""
    folder_paths = sys.modules["folder_paths"]
    theirs = [folder for folder in folder_paths.get_folder_paths("custom_nodes") if not Path(folder).is_relative_to(home)]
    return {**{kind: "\n".join(map(str, found)) for kind, found in call.places.models.items() if found}, "custom_nodes": "\n".join(theirs)}


def _command(last: places.LastStart, folder: Path, port: int, on_card: bool) -> list[str]:
    words = list(last.arguments)
    main = next((n for n, word in enumerate(words) if word.replace("\\", "/").rsplit("/", 1)[-1] == "main.py"), None)
    if main is None:
        raise Trouble("cannot_try_packs", folder=last.folder)
    known, kept, rest = {**_KEPT, **(_KEPT_ON_CARD if on_card else {})}, [], words[main + 1:]
    for n, word in enumerate(rest):
        if word in known:
            kept += rest[n:n + 1 + known[word]]
    return [
        last.python, "-B", *words[:main + 1], *kept, *([] if on_card else ["--cpu"]), "--port", str(port), "--base-directory", str(folder), "--extra-model-paths-config", str(folder / "folders.yaml"),
        "--database-url", "sqlite:///:memory:", "--disable-auto-launch", "--offline",
    ]


def _surroundings(plan: Path, on_card: bool) -> dict[str, str]:
    """Nothing is downloaded or installed during a trial. Text encoding stays the person's own, because packs fail on it."""
    ours = {at_start.TRY: str(plan), "HF_HUB_OFFLINE": "1", "PIP_NO_INDEX": "1", "PIP_NO_INPUT": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    return {**os.environ, **ours, **({} if on_card else {"CUDA_VISIBLE_DEVICES": "-1"})}


def free_port() -> int:
    """Below the ports a system gives to outgoing connections. Among those, asking a port that nobody listens on yet can reach the asker itself."""
    for port in random.sample(range(20000, 30000), 200):
        with socket.socket() as asked:
            try:
                asked.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise OSError("no free port")


def _failures(log: Path) -> dict[str, str]:
    found = {}
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if said := _FAILED.search(line):
            found[re.split(r"[\\/]", said["path"] or said["path2"])[-1]] = _COLOUR.sub("", said["said"] or said["said2"])[:200]
    return found


def last_words(log: Path, ended: int | None) -> str:
    """The last line that names an error. A program that is simply gone leaves none."""
    lines = [_COLOUR.sub("", line).strip() for line in log.read_text(encoding="utf-8", errors="replace").splitlines()]
    telling = [line for line in lines if re.match(r"[\w.]*(Error|Exception)\b|\[ERROR\]|Fatal|Windows fatal", line)]
    return telling[-1][:200] if telling else f"exit code {ended}" if ended is not None else f"no answer after {LONGEST_START} s"


def _end(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    process.kill()
    process.wait(30)
