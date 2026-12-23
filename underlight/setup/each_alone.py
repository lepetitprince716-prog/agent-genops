"""Take every part alone into a ComfyUI that has nothing else of ours, start it, and run the part's own tests inside the piece:
`python -m underlight.setup.each_alone <ComfyUI folder> [part ...] [--at-once 3] [--port 8380]`. Nothing draws, and that ComfyUI itself is only read."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from itertools import count, islice
from pathlib import Path
from queue import Queue
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen

from ..hub import places
from . import placing
from .layers import pack
from .taking import Piece

_IN_PAGE = re.compile(r"""(?:src|href)=["']([^"'#]+)""")
_IN_CODE = re.compile(r"""(?:from|import)\s*\(?\s*['"]([./][^'"]+)""")
_IN_STYLE = re.compile(r"""(?:url\(|@import\s)\s*["']?([^"')]+)""")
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
    free = [*islice(filter(_is_free, count(args.port)), args.at_once)]
    for port in free:
        ports.put(port)

    offered = _of_the_whole(args.comfyui.resolve(), free[0])

    def alone(part: str) -> list[str]:
        port = ports.get()
        try:
            wrong = tried(args.comfyui.resolve(), part, port, offered, not args.no_tests)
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


def tried(comfyui: Path, part: str, port: int, offered: set[str], with_tests: bool) -> list[str]:
    piece, wrong = Piece.of([part]), []
    with tempfile.TemporaryDirectory(prefix=f"underlight-{part}-", ignore_cleanup_errors=True) as folder:
        base = Path(folder)
        _make_folders(base)
        piece.write(base / "custom_nodes" / placing.PIECE)
        with _running(comfyui, base, port) as log:
            if missing := sorted({name for name in offered if pack().nodes.get(name) == part} - _nodes(port, placing.PIECE)):
                wrong.append(f"nodes that are not there: {', '.join(missing)}")
            if piece.page and (dead := _dead_ends(port)):
                wrong.append(f"the page asks for what is not there: {', '.join(dead)}")
            said = log.read_text("utf-8", "replace")
            if broken := [line for line in said.splitlines() if placing.PIECE in line and ("IMPORT FAILED" in line or "File " in line or "Error" in line)]:
                wrong.append("\n".join(broken[:20]))
        if with_tests and (missed := _own_tests(comfyui, base / "alone" / placing.PIECE, part)):
            wrong.append(missed)
    return wrong


def _of_the_whole(comfyui: Path, port: int) -> set[str]:
    """Some nodes are only there for builders, so what a part owes is what the whole pack offers."""
    with tempfile.TemporaryDirectory(prefix="underlight-whole-", ignore_cleanup_errors=True) as folder:
        base = Path(folder)
        _make_folders(base)
        shutil.copytree(places.PACK, base / "custom_nodes" / placing.WHOLE, ignore=shutil.ignore_patterns("__pycache__", ".state"))
        with _running(comfyui, base, port):
            return _nodes(port, placing.WHOLE)


def _is_free(port: int) -> bool:
    """Another ComfyUI that answers there would be taken for the one with the part."""
    with socket.socket() as there:
        there.settimeout(1)
        return there.connect_ex(("127.0.0.1", port)) != 0


def _make_folders(base: Path) -> None:
    for name in _FOLDERS:
        (base / name).mkdir()


def _nodes(port: int, folder: str) -> set[str]:
    return {name for name, node in _asked(port, "/object_info").items() if node.get("python_module", "").endswith(folder)}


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


def _dead_ends(port: int) -> list[str]:
    """Everything the page loads when it opens, and what those files load. One module that is missing leaves the page empty."""
    seen, dead = ["/underlight/"], []
    for path in seen:
        try:
            with urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as answer:
                text = answer.read().decode("utf-8", "replace") if path.endswith(("/", ".js", ".css")) else ""
        except HTTPError:
            dead.append(path)
            continue
        asked = (_IN_CODE if path.endswith(".js") else _IN_STYLE if path.endswith(".css") else _IN_PAGE).findall(text)
        seen += [one for one in dict.fromkeys(urlsplit(urljoin(path, link)).path for link in asked if "$" not in link and not link.startswith("data:")) if one not in seen]
    return dead


def _own_tests(comfyui: Path, piece: Path, part: str) -> str:
    """In a folder named as `take` names it. With ComfyUI beside them the tests of its nodes run too."""
    Piece.of([part], tests=True).write(piece)
    if not [*(piece / part).rglob("test_*.py"), *(piece / part).glob("**/tests/__main__.py")]:
        return ""
    done = subprocess.run([sys.executable, "-B", str(piece / "check.py"), part], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_TESTS, env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, (str(comfyui), os.environ.get("PYTHONPATH"))))})
    return "" if done.returncode == 0 else (done.stdout + done.stderr)[-15000:]


if __name__ == "__main__":
    sys.exit(main())
