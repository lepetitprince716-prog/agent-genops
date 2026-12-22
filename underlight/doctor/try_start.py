"""Starts ComfyUI up to the point where it would open its door, in a process of its own, and names the pack that stops it."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..hub import Trouble, places

WATCH = Path(__file__).with_name("watched_start.py")
STUCK = 15
_OURS = {"--auto-launch", "--windows-standalone-build"}


@dataclass(frozen=True)
class Tried:
    """`pack` is the culprit's name in custom_nodes, empty when the start failed for another reason. `slow`: it was
    still getting on when the time was up."""

    how: Literal["starts", "stops", "hangs", "slow"]
    pack: str = ""
    said: str = ""
    seconds: float = 0


def try_start(last: places.LastStart, packs: list[str], seconds: float) -> Tried:
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="underlight-") as away:
        note, output = Path(away, "note.jsonl"), Path(away, "output.txt")
        with output.open("wb") as sink:
            process = subprocess.Popen(_command(last, packs, note), cwd=last.folder, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                process.wait(seconds)
                late = False
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(10)
                late = True
        quiet = time.time() - max(file.stat().st_mtime for file in (note, output) if file.exists())
        steps = [json.loads(line) for line in note.read_text(encoding="utf-8").splitlines()] if note.exists() else []
        text = output.read_text(encoding="utf-8", errors="replace")
    end = steps[-1] if steps else {}
    spent = round(time.monotonic() - began, 1)
    if end.get("starts"):
        return Tried("starts", seconds=spent)
    if late and quiet < STUCK:
        return Tried("slow", seconds=spent)
    return Tried("hangs" if late else "stops", end.get("pack", ""), end.get("said") or last_words(text, sure=bool(end.get("pack"))), spent)


def last_words(text: str, sure: bool = False) -> str:
    """The line of an output that says what went wrong. With `sure`, nothing rather than a line that may mean anything."""
    lines = [line.strip() for line in re.sub(r"\x1b\[\d*m", "", text).splitlines() if line.strip()]
    telling = [line for line in lines if "Error" in line or "Exception" in line or "fatal" in line.lower()]
    return (telling or ([] if sure else lines) or [""])[-1][:300]


def _command(last: places.LastStart, packs: list[str], note: Path) -> list[str]:
    words = list(last.arguments)
    main = next((n for n, word in enumerate(words) if word.replace("\\", "/").rsplit("/", 1)[-1] == "main.py"), None)
    if main is None:
        raise Trouble("cannot_try_start", folder=last.folder)
    kept = [word for word in words[main + 1:] if word not in _OURS]
    if "--disable-all-custom-nodes" not in kept:
        kept += ["--disable-all-custom-nodes", *(["--whitelist-custom-nodes", *packs] if packs else [])]
    return [last.python, *words[:main], str(WATCH), str(note), words[main], *kept, "--disable-auto-launch", "--quick-test-for-ci"]
