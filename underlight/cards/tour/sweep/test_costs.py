"""What an operation costs is counted in files, folders and questions to ComfyUI, not in seconds: a busy computer changes none of them.

costs.json holds what each took. One that takes half as much again is red, and so is the page when it asks for more at its opening or asks on while nobody does anything.
`python -m underlight.cards.tour.sweep.test_costs --count` writes it anew."""
from __future__ import annotations

import json
import sys
import time
import unittest
from collections import Counter
from pathlib import Path
from typing import Any

from underlight.cards.tour.browser import Browser
from underlight.cards.tour.sweep.sweep import STILL, Stand
from underlight.cards.tour.sweep.test_hand import has_browser
from underlight.cards.tour.sweep.test_walk import Walker

KNOWN = Path(__file__).with_name("costs.json")
SHEETS = 12
ABOUT_THIS_COMPUTER = {"check_computer", "list_ai", "list_comfyui"}
"""They look at the drives of the real one, so everybody counts something else."""


def counted() -> dict[str, dict[str, int]]:
    stand = Stand()
    try:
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
            stand.do(name, **given)  # What is read once and kept is not counted.
            stand.ask("/stand/work")
            tries = []
            for _ in range(3):  # The desk also does something of its own now and then. The cheapest of three has none of it.
                stand.do(name, **given)
                tries.append(stand.ask("/stand/work"))
            costs[name] = {what: min(one.get(what, 0) for one in tries) for what in tries[0]}
        return costs
    finally:
        stand.close()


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
