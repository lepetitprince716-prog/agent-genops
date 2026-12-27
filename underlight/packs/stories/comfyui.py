"""A ComfyUI for one story: started the way a person starts it, spoken to the way the page speaks to it."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from underlight.packs.room import free_port

PACK = Path(__file__).resolve().parents[2]


class ComfyUI:
    """`base` holds the person's folders. With none, the ComfyUI's own are used."""

    def __init__(self, engine: Path, base: Path | None, practice: Path, language: str) -> None:
        self.engine, self.base, self.language = engine, base, language
        self.code = engine / "ComfyUI" if (engine / "ComfyUI" / "main.py").is_file() else engine
        self.user = (base or self.code) / "user"
        self.packs = (base or self.code) / "custom_nodes"
        self.log = practice.parent / "comfyui.log"
        self._practice, self._running = practice, None
        self.port = free_port()
        self.packs.mkdir(parents=True, exist_ok=True)
        if not (self.packs / PACK.name).exists():
            shutil.copytree(PACK, self.packs / PACK.name, ignore=shutil.ignore_patterns("__pycache__", ".state"))

    def start(self) -> bool:
        """Whether it answers. False when it ended before that."""
        python = next((path for path in (self.engine / "python_embeded" / "python.exe", self.code / ".venv" / "Scripts" / "python.exe", self.code / "venv" / "Scripts" / "python.exe", self.code / "venv" / "bin" / "python") if path.is_file()))
        words = [str(python), "-B", "-s", str(self.code / "main.py"), "--port", str(self.port), "--cpu", "--disable-auto-launch", "--database-url", "sqlite:///:memory:"]
        words += ["--base-directory", str(self.base)] if self.base else []
        known = {**os.environ, "CUDA_VISIBLE_DEVICES": "-1", "UNDERLIGHT_DEV": "1", "UNDERLIGHT_PRACTICE_PACKS": str(self._practice), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        with self.log.open("ab") as log:
            self._running = subprocess.Popen(words, cwd=self.engine, env=known, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        while self._running.poll() is None:
            try:
                self.get("/api/system_stats")
                time.sleep(3)
                return True
            except OSError:
                time.sleep(0.5)
        return False

    def stop(self) -> None:
        if self._running and self._running.poll() is None:
            self._running.terminate()
            self._running.wait(30)

    def get(self, path: str) -> Any:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=60) as answer:
            return json.loads(answer.read())

    def do(self, operation: str, **given: Any) -> dict[str, Any]:
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/underlight/do/{operation}?language={self.language}", json.dumps(given).encode(), {"Content-Type": "application/json", "X-Underlight": "1"})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.loads(answer.read())
        except urllib.error.HTTPError as refused:
            return json.loads(refused.read())

    def add(self, pack: str, **more: Any) -> dict[str, Any]:
        """The person clicks "Add" and waits. The answer is what the desk shows in the end."""
        begun = self.do("add_pack", pack=pack, **more)
        if not begun["ok"] or "task" not in begun["result"]:
            return begun
        while (answer := self.do("wait", id=begun["result"]["task"]))["ok"] and answer["result"].get("state") == "running":
            time.sleep(0.5)
        return answer

    def pack(self, id: str) -> dict[str, Any]:
        return next(pack for pack in self.do("list_packs")["result"]["packs"] if pack["id"] == id)

    def pack_nodes(self) -> dict[str, str]:
        """Every node that came with a pack, and the folder it came from."""
        return {name: node["python_module"].removeprefix("custom_nodes.") for name, node in self.get("/api/object_info").items() if node["python_module"].startswith("custom_nodes.")}
