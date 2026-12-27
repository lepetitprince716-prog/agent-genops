"""A hand and an AI at one desk, both quick, on a line that is slow and answers out of order. In the end the page shows what is there, as one that was opened just now does.

The steps are drawn by lot from what the page offers, so what is new on it takes part from its first day."""
from __future__ import annotations

import contextlib
import os
import random
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from underlight.cards import posters
from underlight.cards.tour.sweep.sweep import CONTROLS, STILL, Sweep, View

FROM, SEEDS, STEPS = int(os.environ.get("UNDERLIGHT_FROM", "1")), int(os.environ.get("UNDERLIGHT_SEEDS", "2")), int(os.environ.get("UNDERLIGHT_PRESSES", "18"))
SLOW = """
let lot = given[0]
const next = () => (lot = (lot * 48271) % 2147483647) / 2147483647
const plain = window.fetch.bind(window)
window.pending = 0
window.twice = []
const underway = [], writes = new Set(given[2])
window.fetch = async (...asked) => { window.pending++; const what = asked[1]?.method === 'POST' && writes.has(String(asked[0]).split('?')[0].split('/').at(-1)) && asked[0] + asked[1].body; if (what && underway.includes(what)) window.twice.push(what); underway.push(what); try { const answer = await plain(...asked); await new Promise(done => setTimeout(done, next() * given[1])); return answer } finally { window.pending--; underway.splice(underway.indexOf(what), 1) } }
"""
ONCE = ["ask_ai", "open_ai", "connect_ai", "start_setup", "restart_comfyui", "add_pack", "try_pack_again", "get_trainer", "train_run", "train_again", "train_compare", "train_words"]
"""What sets a program, a download or somebody's paid AI going. Two presses of Generate are two orders, and a version put on top twice lies there once."""
SETTLED = """
for (let n = 0, calm = 0; n < 200 && calm < 5; n++) { await new Promise(done => setTimeout(done, 60)); calm = window.pending ? 0 : calm + 1 }
"""
SHOWN = """
const file = one => new URL(one.currentSrc || one.src, location).pathname.replace('/underlight/picture/', '')
// A press fetches its pictures when it is looked at and lets go of them when it is far away.
const press = []
for (const one of [...document.querySelectorAll('article.press')].slice(0, 2)) {
  one.scrollIntoView()
  let its = ''
  for (let n = 0; n < 20 && !its; n++) { await new Promise(done => setTimeout(done, 50)); its = [...one.querySelectorAll('img')].filter(one => one.src).map(file).join(' ') }
  if (its) press.push(its)
}
return { feed: press, bar: [...document.querySelectorAll('#bar > button, #bar > nav > button')].filter(seen).map(one => one.innerText.trim()), bags: [...document.querySelectorAll('#bags button')].filter(seen).length }
"""
LEAVES = ("Text to image", "Train", "Show in folder", "Open the", "ComfyUI", "Undo", "Archive", "Remove", "All", "Favourites", "4", "8", "16")


def has_browser() -> bool:
    try:
        return bool(posters.find_browser())
    except posters.BrowserNotFound:
        return False


@unittest.skipUnless(has_browser(), "needs a browser")
class Hand(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sweep = Sweep(hands=1)
        cls.addClassCleanup(cls.sweep.close)
        with ThreadPoolExecutor(1) as beside:
            cls.other = beside.submit(cls.sweep.browser).result()

    def walk(self, seed: int, slow: bool) -> None:
        chance, browser, stand, done = random.Random(seed), self.sweep.browser(), self.sweep.stand(), []
        with contextlib.closing(stand):
            browser.ask("Emulation.setDeviceMetricsOverride", width=1280, height=1000, deviceScaleFactor=1, mobile=False)
            self.sweep.go(browser, stand, View("the desk", ()), "en")
            browser.js(SLOW, seed, 350 if slow else 0, ONCE)
            for _ in range(STEPS):
                match chance.randrange(6):
                    case 0:
                        # What was pressed before may still lay another slip, which has a field of its own. After that only the AI moves.
                        browser.js(SETTLED + STILL)
                        if chance.random() < 0.5:
                            paper = chance.choice(stand.do("list_sheets")["result"]["sheets"])
                            done.append(f"an AI draws again on {paper['id']} and meanwhile:")
                            stand.do("draw", idea="", sheet=paper["id"], once_more=True, _door="chat")
                        words = f"boat {chance.randrange(1000)}"
                        typed = browser.js("const it = deep(document, 'textarea').find(one => seen(one) && !one.disabled); if (!it) return false; it.focus(); it.value = given[0]; it.dispatchEvent(new InputEvent('input', { bubbles: true, data: given[0] })); return true", words)
                        done.append(f"type {words}" if typed else "no field")
                        if typed:
                            browser.js("await new Promise(done => setTimeout(done, given[0]))", chance.randrange(900))
                            self.assertTrue(browser.js("return deep(document, 'textarea').some(one => one.value === given[0])", words), f"the words went from under the hand after {done[-6:]}")
                    case 1:
                        paper = chance.choice(stand.do("list_sheets")["result"]["sheets"])
                        done.append(f"an AI draws again on {paper['id']}")
                        stand.do("draw", idea="", sheet=paper["id"], once_more=True, _door="chat")
                    case 2:
                        done.append("Escape")
                        for kind in ("keyDown", "keyUp"):
                            browser.ask("Input.dispatchKeyEvent", type=kind, key="Escape", code="Escape", windowsVirtualKeyCode=27)
                    case _:
                        offers = [one for one in browser.js(CONTROLS + "return found.map(({ where, nth, says }) => ({ where, nth, says }))") if not one["says"].startswith(LEAVES)]
                        if not offers:
                            continue
                        press = chance.choice(offers)
                        done.append(f"press {press['says'] or press['where']}")
                        browser.js(CONTROLS + "const it = found.find(one => one.where === given[0] && one.nth === given[1])?.one; it?.click(); if (given[2] && it?.isConnected && !it.disabled) it.click()", press["where"], press["nth"], chance.random() < 0.3)
                        self.assertEqual(browser.js("return window.twice"), [], f"a second press while the first is under way does the same again, after {done[-4:]}")
                self.assertEqual(browser.said, [], f"after {done}")
            stand.hold("go")
            for paper in stand.do("list_sheets")["result"]["sheets"]:
                stand.done(paper["id"])
            browser.js(SETTLED)
            self.assertEqual(stand.faults(), [], done)
            self.assertEqual(browser.said, [], done)
            self.sweep.go(self.other, stand, View("the desk", ()), "en")
            anew, end = self.shown(self.other), time.monotonic() + 20
            # The last events are still on their way on a busy computer. What has not come after that does not come.
            while (left := self.shown(browser))["feed"] and left != anew and time.monotonic() < end:
                time.sleep(0.3)
            if left["feed"]:
                self.assertEqual(left, anew, f"the page and one opened just now differ after {done}")

    def shown(self, browser: Any) -> dict[str, Any]:
        return browser.js(STILL + SHOWN)

    def test_quick(self) -> None:
        for seed in range(FROM, FROM + SEEDS):
            with self.subTest(seed=seed):
                self.walk(seed, slow=False)

    def test_on_a_slow_line(self) -> None:
        for seed in range(FROM, FROM + SEEDS):
            with self.subTest(seed=seed):
                self.walk(seed, slow=True)


if __name__ == "__main__":
    unittest.main()
