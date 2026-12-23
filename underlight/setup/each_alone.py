"""Take every part alone into a ComfyUI that has nothing else of ours, start it, and run the part's own tests inside the piece:
`python -m underlight.setup.each_alone <ComfyUI folder> [part ...] [--at-once 3] [--port 8380]`. Nothing draws, and that ComfyUI itself is only read."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from typing import Any
from urllib.error import URLError
from urllib.request import urlopen

from ..hub import places
from . import placing
from .layers import pack
from .taking import Piece

_STARTS = 180
_TESTS = 900
_FOLDERS = ("custom_nodes", "models", "input", "output", "user", "temp")


def main() -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("comfyui", type=Path)
    asked.add_argument("parts", nargs="*")
    asked.add_argument("--at-once", type=int, default=3)
    asked.add_argument("--port", type=int, default=8380)
    asked.add_argument("--no-tests", action="store_true")
    args = asked.parse_args()
    ports: Queue[int] = Queue()
    for number in range(args.at_once):
        ports.put(args.port + number)

    def alone(part: str) -> list[str]:
        port = ports.get()
        try:
            wrong = tried(args.comfyui.resolve(), part, port, not args.no_tests)
        except Exception as error:
            wrong = [f"{type(error).__name__}: {error}"]
        finally:
            ports.put(port)
        print(f"{'FAIL' if wrong else 'ok  '} {part}", *wrong, sep="\n     " if wrong else " ", flush=True)
        return wrong

    parts = args.parts or sorted(pack().parts - {"dev"})
    with ThreadPoolExecutor(args.at_once) as pool:
        failed = [part for part, wrong in zip(parts, pool.map(alone, parts)) if wrong]
    print(f"{len(parts) - len(failed)} of {len(parts)} parts stand alone" + (f", not: {', '.join(failed)}" if failed else ""))
    return bool(failed)


def tried(comfyui: Path, part: str, port: int, with_tests: bool) -> list[str]:
    piece, wrong = Piece.of([part]), []
    with tempfile.TemporaryDirectory(prefix=f"underlight-{part}-", ignore_cleanup_errors=True) as folder:
        base = Path(folder)
        for name in _FOLDERS:
            (base / name).mkdir()
        piece.write(base / "custom_nodes" / placing.PIECE)
        with _running(comfyui, base, port) as log:
            nodes = _asked(port, "/object_info")
            ours = {name for name in nodes if nodes[name].get("python_module", "").endswith(placing.PIECE)}
            due = {name for name, owner in pack().nodes.items() if owner == part}
            if missing := sorted(due - ours):
                wrong.append(f"nodes that are not there: {', '.join(missing)}")
            if piece.page and b"<html" not in _page(port).lower():
                wrong.append("the page does not open")
            said = log.read_text("utf-8", "replace")
            if broken := [line for line in said.splitlines() if placing.PIECE in line and ("IMPORT FAILED" in line or "File " in line or "Error" in line)]:
                wrong.append("\n".join(broken[:20]))
        if with_tests and (missed := _own_tests(comfyui, base / "tests" / "underlight", part)):
            wrong.append(missed)
    return wrong


@contextmanager
def _running(comfyui: Path, base: Path, port: int) -> Iterator[Path]:
    log = base / "log.txt"
    words = ["--port", str(port), "--listen", "127.0.0.1", "--base-directory", str(base), "--database-url", "sqlite:///:memory:", "--disable-auto-launch", "--cpu"]
    with log.open("wb") as out:
        program = subprocess.Popen([sys.executable, "-B", str(comfyui / "main.py"), *words], stdout=out, stderr=subprocess.STDOUT, env={**os.environ, "CUDA_VISIBLE_DEVICES": ""})
    try:
        for _ in range(_STARTS):
            if program.poll() is not None:
                break
            try:
                _asked(port, "/system_stats")
                break
            except (URLError, OSError):
                time.sleep(1)
        yield log
    finally:
        program.terminate()
        program.wait(30)


def _asked(port: int, path: str) -> dict[str, Any]:
    with urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as answer:
        return json.load(answer)


def _page(port: int) -> bytes:
    with urlopen(f"http://127.0.0.1:{port}/underlight/", timeout=30) as answer:
        return answer.read()


def _own_tests(comfyui: Path, piece: Path, part: str) -> str:
    """The tests say `underlight`, so the piece they run in has that name. With ComfyUI beside them those of its nodes run too."""
    Piece.of([part], tests=True).write(piece)
    if not [*(piece / part).rglob("test_*.py"), *(piece / part).glob("**/tests/__main__.py")]:
        return ""
    done = subprocess.run([sys.executable, "-B", str(piece / "check.py"), part], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_TESTS, env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, (str(comfyui), os.environ.get("PYTHONPATH"))))})
    return "" if done.returncode == 0 else (done.stdout + done.stderr)[-15000:]


if __name__ == "__main__":
    sys.exit(main())
