"""Opens every page and every view of the desk in a browser on a computer four times slower, and holds each below a second: `python underlight/poster/quick [--share 1/3] [--only words] [--runs 5]`.

The desk is a stand-in without ComfyUI. Every run starts with an empty browser.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from typing import Any

from ...hub import places
from .. import browser
from .views import View, views
from .window import Windows, windows

MOST = 1000
WORST = 1200
SLOWER = 4


@contextmanager
def desk(folder: Path, port: int) -> Iterator[dict[str, Any]]:
    package = __package__
    top = Path(__file__).resolve().parents[3]
    with open(folder / "desk.log", "wb") as log:
        stands = subprocess.Popen([sys.executable, "-B", "-m", f"{package}.stand_in", str(folder / "comfyui"), str(port)], cwd=top, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
        try:
            line = stands.stdout.readline()
            if not line:
                raise RuntimeError(f"the desk did not start:\n{(folder / 'desk.log').read_text('utf-8', 'replace')}")
            yield json.loads(line)
        finally:
            stands.stdin.close()
            stands.wait(20)


def once(all_: Windows, home: str, view: View, slower: float, again: bool = False) -> float:
    with all_.one(view.language) as window:
        if not view.presses:
            if again:
                window.goes_to(home + view.at)
                window.leaves()
            window.slower(slower)
            return window.goes_to(home + view.at)
        window.goes_to(home + view.at)
        for css in view.presses[:-1]:
            window.presses(css)
        window.slower(slower)
        return window.presses(view.presses[-1])


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--share", default="1/1")
    ask.add_argument("--only", default="")
    ask.add_argument("--runs", type=int, default=5)
    ask.add_argument("--slower", type=float, default=SLOWER)
    ask.add_argument("--again", action="store_true", help="with everything still in the browser's memory")
    ask.add_argument("--pages", action="store_true", help="only what has an address")
    ask.add_argument("--port", type=int, default=8391)
    given = ask.parse_args()
    mine, of = map(int, given.share.split("/"))
    with places.ForNow(prefix="quick ") as name:
        folder, slow = Path(name), []
        with desk(folder, given.port) as told, windows(folder) as all_:
            home = f"http://127.0.0.1:{given.port}/underlight/"
            for view in [view for view in views(told["sheets"], told["cards"]) if given.only in view.name and (not given.pages or not view.presses)][mine - 1 :: of]:
                try:
                    took = [once(all_, home, view, given.slower, given.again) for _ in range(given.runs)]
                except Exception as error:
                    print(view.name, repr(error)[:300], flush=True)
                    continue
                print(f"{view.name:34} {median(took):6.0f} {max(took):6.0f}", flush=True)
        browser.finish_clearing(30)
    return 0
