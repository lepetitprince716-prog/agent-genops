"""Starts ComfyUI up to the point where it would open its door, in a process of its own, and names the pack that stops it."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..hub import Trouble, places
from ..setup.process import work_of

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
    # The Python of a venv is two processes, and the second one lets go of its files a moment later.
    with tempfile.TemporaryDirectory(prefix="underlight-", ignore_cleanup_errors=True) as away:
        note, output = Path(away, "note.jsonl"), Path(away, "output.txt")
        with output.open("wb") as sink:
            process = subprocess.Popen(_command(last, packs, note), cwd=last.folder, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            stuck = _follow(process, seconds, lambda: (os.fstat(sink.fileno()).st_size, note.stat().st_size) if note.exists() else None)
            late = process.poll() is None
            if late:
                process.kill()
                process.wait(30)
        steps = [json.loads(line) for line in note.read_text(encoding="utf-8").splitlines()] if note.exists() else []
        text = output.read_text(encoding="utf-8", errors="replace")
    end = steps[-1] if steps else {}
    spent = round(time.monotonic() - began, 1)
    if end.get("starts"):
        return Tried("starts", seconds=spent)
    if late and not stuck:
        return Tried("slow", seconds=spent)
    return Tried("hangs" if late else "stops", end.get("pack", ""), end.get("said") or last_words(text, sure=bool(end.get("pack"))), spent)


def _follow(process: subprocess.Popen, seconds: float, written: Callable[[], object]) -> bool:
    """Waits for the end of a start, and says whether it hangs: for a while it wrote, calculated and read nothing. A slow computer is still at work."""
    until, seen, moved = time.monotonic() + seconds, None, time.monotonic()
    while time.monotonic() < until:
        try:
            process.wait(0.2)
            return False
        except subprocess.TimeoutExpired:
            now = written(), work_of(process.pid)
        # Before Python has opened the note, the computer has not come round to it yet.
        if now != seen or now[0] is None:
            seen, moved = now, time.monotonic()
        elif time.monotonic() - moved > STUCK:
            return True
    return False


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
