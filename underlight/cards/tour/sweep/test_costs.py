"""What an operation costs is counted in files, folders and questions to ComfyUI, not in seconds: a busy computer changes none of them.

costs.json holds what each took. One that takes half as much again is red, and so is the page when it asks for more at its opening or asks on while nobody does anything.
`python -m underlight.cards.tour.sweep.test_costs --count` writes it anew."""
from __future__ import annotations

import contextlib
import json
import os
import socket
import sys
import threading
import time
import unittest
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from underlight.cards.tour.browser import Browser
from underlight.cards.tour.sweep.sweep import STILL, Stand
from underlight.cards.tour.sweep.test_hand import has_browser
from underlight.cards.tour.sweep.test_walk import Walker

KNOWN = Path(__file__).with_name("costs.json")
SHEETS = 12
ABOUT_THIS_COMPUTER = {"check_computer", "list_ai", "list_comfyui"}
"""They look at the drives of the real one, so everybody counts something else."""


@contextlib.contextmanager
def an_ear() -> Iterator[tuple[Stand, list[str]]]:
    """What starts inside believes that this computer has a proxy, as many have one. Whatever that hears would have gone to another computer."""
    heard: list[str] = []

    def listen() -> None:
        with contextlib.suppress(OSError):
            while True:
                with ear.accept()[0] as caller:
                    caller.settimeout(5)
                    heard.append(caller.recv(200).decode(errors="replace").split("\r\n")[0])

    with socket.create_server(("127.0.0.1", 0)) as ear:
        threading.Thread(target=listen, daemon=True).start()
        there = "http://127.0.0.1:{}".format(ear.getsockname()[1])
        with mock.patch.dict(os.environ, {name: there for name in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")}):
            stand = Stand()
        try:
            yield stand, heard
        finally:
            stand.close()


def counted() -> dict[str, dict[str, int]]:
    with an_ear() as (stand, heard):
        costs = costs_of(stand)
    if heard:
        raise AssertionError(f"the stand reached another computer: {heard}")
    return costs


def costs_of(stand: Stand) -> dict[str, dict[str, int]]:
    for number in range(SHEETS):
        stand.do("draw", idea=f"a boat {number}")
    for paper in stand.do("list_sheets")["result"]["sheets"]:
        stand.done(paper["id"])
    costs: dict[str, dict[str, int]] = {}
    if has_browser():
        costs |= of_the_page(stand)
    walker = Walker(stand, 1)
    for name, schema in sorted(walker.operations.items()):
        if name in walker.writing or name in ABOUT_THIS_COMPUTER:
            continue
        given = {one: walker.fits(one, its, walker.sheets()[-1]) for one, its in schema["properties"].items() if one in schema["required"]}
        first = stand.do(name, **given)  # What is read once and kept is not counted.
        if first.get("trouble", {}).get("code") == "our_fault":  # Without torch it breaks off early, and that would be counted as cheap.
            continue
        stand.ask("/stand/work")
        tries = []
        for _ in range(3):  # The desk also does something of its own now and then. The cheapest of three has none of it.
            stand.do(name, **given)
            tries.append(stand.ask("/stand/work"))
        costs[name] = {what: min(one.get(what, 0) for one in tries) for what in tries[0]}
    return costs


def of_the_page(stand: Stand) -> dict[str, dict[str, int]]:
    browser = Browser()
    try:
        browser.open(f"{stand.address}/underlight/?language=en")
        browser.until("return document.querySelectorAll('article.press img').length > 3", what="the feed")
        browser.js(STILL)
        asked = "return performance.getEntriesByType('resource').map(one => new URL(one.name).pathname)"
        opening: list[str] = browser.js(asked)
        stand.ask("/stand/work")
        time.sleep(4)  # guards: whether it asks on while nobody does anything shows only when time passes
        after: list[str] = browser.js(asked)
        questions = stand.ask("/stand/work").get("questions", 0)
        most = Counter(opening).most_common(1)[0][1]
        return {"the page opens": {"requests": len(opening), "the same again": most, "pictures": sum("/picture/" in one for one in opening), "things": browser.js("return document.querySelectorAll('*').length")},
                "the page rests": {"requests": len(after) - len(opening), "questions": questions}}
    finally:
        browser.close()


class Costs(unittest.TestCase):
    def test_nothing_costs_much_more_than_it_did(self) -> None:
        known: dict[str, dict[str, int]] = json.loads(KNOWN.read_text(encoding="utf-8"))
        more = []
        for name, cost in counted().items():
            for what, count in cost.items():
                before = known.get(name, {}).get(what, 0)
                if count > max(before * 1.5, before + 6) and name in known:
                    more.append(f"{name}: {count} {what} instead of {before}")
                elif name not in known and count > 60:
                    more.append(f"{name} is new and takes {count} {what}")
        self.assertEqual(more, [], "if it has to be so: python -m underlight.cards.tour.sweep.test_costs --count")


def main() -> Any:
    if "--count" not in sys.argv:
        return unittest.main()
    KNOWN.write_text(json.dumps(counted(), indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return None


if __name__ == "__main__":
    main()
