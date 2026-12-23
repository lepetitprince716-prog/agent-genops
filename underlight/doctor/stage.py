"""A ComfyUI without models for the tests: it loads packs and starts the way the real one does, in half a second."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from .. import machine
from ..hub import Answer, Call, operations, places
from ..models import catalogue
from . import diary, model_files, try_start
from .around import Around, Engine
from .faults import Bench

MAIN = '''
import argparse, importlib.util, os, sys, time, traceback
from pathlib import Path

# The Python inside ComfyUI's portable package has its own ComfyUI on the path.
sys.path.insert(0, str(Path(__file__).parent))
import folder_paths
import nodes
from app import logger

known = argparse.ArgumentParser()
known.add_argument("--port", type=int, default=8188)
known.add_argument("--disable-all-custom-nodes", action="store_true")
known.add_argument("--whitelist-custom-nodes", nargs="+", default=[])
known.add_argument("--quick-test-for-ci", action="store_true")
known.add_argument("--disable-auto-launch", action="store_true")
args = known.parse_args()
packs = [Path(folder, name) for folder in folder_paths.get_folder_paths("custom_nodes") for name in sorted(os.listdir(folder))]
packs = [p for p in packs if not p.name.endswith(".disabled") and not (args.disable_all_custom_nodes and p.name not in args.whitelist_custom_nodes)]


def run(path, key, kept=True):
    spec = importlib.util.spec_from_file_location(key, path)
    module = importlib.util.module_from_spec(spec)
    if kept:
        sys.modules[key] = module
    spec.loader.exec_module(module)


for pack in packs:
    if (pack / "prestartup_script.py").exists():
        run(pack / "prestartup_script.py", str(pack / "prestartup_script"), kept=False)
for pack in packs:
    try:
        run(pack / "__init__.py" if pack.is_dir() else pack, str(pack).replace(".", "_x_"))
        nodes.LOADED_MODULE_DIRS[pack.name] = str(pack)
    except Exception as error:
        logger.logs.append({"m": f"Cannot import {pack} module for custom nodes: {error}\\n"})
if args.quick_test_for_ci:
    sys.exit(0)
import server
server.PromptServer.instance.port = args.port
time.sleep(0.4)
'''
FOLDERS = '''
from pathlib import Path

folder_names_and_paths = {"custom_nodes": ([str(Path(__file__).parent / "custom_nodes")], set())}


def get_folder_paths(kind):
    return folder_names_and_paths[kind][0]
'''
SERVER = '''
class Server:
    pass


class PromptServer:
    instance = Server()
'''
NODES = '''
LOADED_MODULE_DIRS = {}


class SaveImage:
    def save_images(self, images):
        return images
'''


class Stage(unittest.TestCase):
    """`self.call` reaches a closed ComfyUI; `self.open()` gives it one that answers."""

    def setUp(self) -> None:
        self.root = Path(os.path.realpath(self.during(_Folder())))
        for name, text in {"main.py": MAIN, "folder_paths.py": FOLDERS, "server.py": SERVER, "nodes.py": NODES, "app/__init__.py": "", "app/logger.py": "logs = []\n", "comfy/__init__.py": "", "comfy/utils.py": ""}.items():
            (self.root / name).parent.mkdir(exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        ours = self.root / "custom_nodes" / "underlight-sketchiii"
        (ours / "doctor").mkdir(parents=True)
        (ours / "__init__.py").write_text("", encoding="utf-8")
        shutil.copy(places.PACK / "prestartup_script.py", ours)
        for file in (diary.__file__, try_start.WATCH):
            shutil.copy(file, ours / "doctor")
        for folder in ("user/default", "input", "output", "models/vae", "models/loras", "models/diffusion_models", "models/text_encoders"):
            (self.root / folder).mkdir(parents=True)
        kinds = {folder.name: (folder,) for folder in (self.root / "models").iterdir()}
        self.places = places.Places(ours, self.root, self.root / "user", self.root / "input", self.root / "output", kinds)
        self.port = 8900 + os.getpid() % 900
        note = self.root / "last_start.json"
        note.write_text(json.dumps({
            "url": f"http://127.0.0.1:{self.port}", "pid": 0, "python": sys.executable, "arguments": ["-B", "main.py", "--port", str(self.port)], "folder": str(self.root), "comfy": str(self.root),
            "user": str(self.places.user), "input": str(self.places.input), "output": str(self.places.output), "models": {kind: [str(f) for f in found] for kind, found in kinds.items()},
        }), encoding="utf-8")
        self.models = self._small_models()
        # Without psutil only what a start writes shows that it goes on, and a busy computer is silent for seconds.
        for target, name, value in (
            (places, "_LAST_START", note), (diary, "NOTE", ours / ".state" / "start.json"), (machine, "look", lambda **_: COMPUTER),
            (try_start, "WATCH", ours / "doctor" / try_start.WATCH.name), (try_start, "STUCK", 2 if find_spec("psutil") else 10), (Around, "_engine", lambda _: Engine("0.49.0")), (model_files, "catalogue", lambda: self.models), ("underlight.doctor.faults", "catalogue", lambda: self.models),
            ("underlight.models.model_list", "catalogue", lambda: self.models),
        ):
            self.during(mock.patch(f"{target}.{name}", value) if isinstance(target, str) else mock.patch.object(target, name, value))
        model_files.by_name.cache_clear()
        self.addCleanup(model_files.by_name.cache_clear)
        self.during(mock.patch.dict(operations._known, {"get_ready": getting(self._fetch)}))
        diary.write(diary.Start(state="up", folders=[str(self.root / "custom_nodes")], good=[ours.name]))
        self.call = self.closed = Call("en", "page", self.places, None)
        self.bench = Bench(self.call, self.root / "custom_nodes")

    def during(self, context):
        self.addCleanup(context.__exit__, None, None, None)
        return context.__enter__()

    def open(self, history: dict | None = None) -> Comfy:
        comfy = Comfy(history or {})
        self.call = Call("en", "page", self.places, comfy)
        return comfy

    def start(self, wait: float = 120) -> subprocess.Popen:
        """Start the small ComfyUI and wait until it is up, gone, or `wait` is over."""
        self.last = places.last_start()
        process = subprocess.Popen([self.last.python, *self.last.arguments], cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (process.kill(), process.wait()))
        until = time.monotonic() + wait
        while process.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        return process

    def until_loading(self, pack: str) -> None:
        """Wait for the start to say that it has come to this pack, and for the patience of the test to be over."""
        until = time.monotonic() + 120
        while (seen := diary.read()).loading != pack or time.time() - seen.since < 0.2:
            self.assertLess(time.monotonic(), until, seen)
            time.sleep(0.05)

    def do(self, name: str, **given) -> dict:
        return operations.run(name, given, self.call)

    def codes(self) -> dict[str, dict]:
        told = self.do("check_computer")
        self.assertTrue(told["ok"], told)
        self.assertNotIn("Not looked at", told["result"]["fine"])
        return {one["code"]: one for one in told["result"]["wrong"]}

    def _small_models(self) -> dict:
        data = copy.deepcopy(catalogue())
        for number, id in enumerate(data["bundles"]["anima-turbo"]["files"]):
            file = data["files"][id]
            raw = small_model(number + 1)
            file.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            (self.root / "models" / file["folder"] / file["name"]).write_bytes(raw)
        return data

    def _fetch(self, call: Call, model: str) -> Answer:
        for number, id in enumerate(self.models["bundles"][model]["files"]):
            file = self.models["files"][id]
            path = self.root / "models" / file["folder"] / file["name"]
            if not path.exists():
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(small_model(number + 1))
        return Answer({"task": "t-1"})


class Comfy:
    def __init__(self, history: dict) -> None:
        self.history, self.graphs, self.freed = history, [], 0

    def get(self, path: str, **_):
        return self.history if path.startswith("/history") else {}

    def post(self, path: str, body: dict, **_):
        if path == "/prompt":
            self.graphs.append(body["prompt"])
            return {"prompt_id": body.get("prompt_id", "p"), "number": 1, "node_errors": {}}
        self.freed += path == "/free"
        return {}


class _Folder:
    """A temporary folder that a program just closed may still hold for a moment."""

    def __enter__(self) -> str:
        self.kept = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        return self.kept.name

    def __exit__(self, *_: object) -> None:
        self.kept.cleanup()


def getting(function, needed=("model",)) -> operations.Operation:
    """`get_ready` as the hub keeps it, with a download of the test's own."""
    return operations.Operation("get_ready", "", function, {"properties": {"model": {"type": "string"}}, "required": [*needed]}, frozenset({"page", "chat", "shell"}), writes=False, offline=True, asks=None)


def small_model(size: int) -> bytes:
    head = json.dumps({"net.blocks.0.self_attn.q_proj.weight": {"dtype": "F16", "shape": [size, 50], "data_offsets": [0, size * 100]}}).encode()
    return struct.pack("<Q", len(head)) + head + bytes(size * 100)


def computer(**changed) -> machine.Machine:
    known = {
        "graphics": machine.Graphics((machine.Gpu(0, "nvidia", "NVIDIA GeForce RTX 4060", 8188, 7900, "580.88", "Ada", "8.9", machine.Unknown("-"), machine.Unknown("-")),), ()),
        "memory": machine.Memory(32500, 20000, 60000, 40000, machine.PageFile("system", ("C:",), 20000)),
        "disks": (), "system": machine.System("Windows", "11", "26100", "Home", True, False), "troubles": (), "comfyui": machine.Unknown("-"), "ai_clients": (), "seconds": 0.1,
    }
    return machine.Machine(**{**known, **changed})


COMPUTER = computer()
