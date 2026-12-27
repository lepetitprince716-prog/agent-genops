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
ROUNDS = 3
HELP = """What to look at: whether a question waits for the answer of another one before the view stands (`desk/page/index.html` sends the first ones ahead),
whether something is measured after something else was written, so that the page is laid out again and again, and how long the answers take on the server.
`python underlight/poster/quick --only "<view>"` opens one of them alone. The limit is what the person waits for, so it stays."""


@contextmanager
def desk(folder: Path, port: int) -> Iterator[dict[str, Any]]:
    with open(folder / "desk.log", "wb") as log:
        stands = subprocess.Popen([sys.executable, "-B", str(Path(__file__).parent), "stand-in", str(folder / "comfyui"), str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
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
        slower /= window.pace()
        if view.presses or again:
            window.goes_to(home + view.at)
        for css in view.presses[:-1]:
            window.presses(css)
        if not view.presses and again:
            window.goes_blank()
        window.slower(slower)
        return window.presses(view.presses[-1]) if view.presses else window.goes_to(home + view.at)


def held(all_: Windows, home: str, view: View, given: argparse.Namespace) -> bool:
    """Other work on the computer only ever adds time. So a view that is too slow is opened again, and the quietest round counts."""
    rounds: list[list[float]] = []
    while len(rounds) < ROUNDS and not any(map(quick, rounds)):
        rounds.append([once(all_, home, view, given.slower, given.again) for _ in range(given.runs)])
    best = min(rounds, key=lambda took: (not quick(took), median(took)))
    print(f"{'ok  ' if quick(best) else 'SLOW'} {view.name:32} {median(best):5.0f} ms, at worst {max(best):5.0f}{f'   in round {len(rounds)}' if len(rounds) > 1 else ''}", flush=True)
    return quick(best)


def quick(took: list[float]) -> bool:
    return median(took) < MOST and max(took) <= WORST


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--share", default="1/1", metavar="1/3")
    ask.add_argument("--only", default="", metavar="words", help="views with these words in their name")
    ask.add_argument("--pages", action="store_true", help="only what has an address")
    ask.add_argument("--runs", type=int, default=5)
    ask.add_argument("--slower", type=float, default=SLOWER)
    ask.add_argument("--again", action="store_true", help="with everything still in the browser's memory")
    ask.add_argument("--port", type=int, default=8391)
    given = ask.parse_args()
    mine, of = map(int, given.share.split("/"))
    with places.ForNow(prefix="quick ") as name:
        folder = Path(name)
        with desk(folder, given.port) as told, windows(folder) as all_:
            home = f"http://127.0.0.1:{given.port}/underlight/"
            asked = [view for view in views(told["sheets"], told["cards"]) if given.only in view.name and not (given.pages and view.presses)][mine - 1 :: of]
            once(all_, home, asked[0], 1)  # what the desk reads once after its start is no part of any page
            slow = [view.name for view in asked if not held(all_, home, view, given)]
        browser.finish_clearing(30)
    if slow:
        print(f"\n{len(slow)} of {len(asked)} take longer than {MOST} ms, or once longer than {WORST}: {', '.join(slow)}.\n{HELP}")
    return 1 if slow else 0
