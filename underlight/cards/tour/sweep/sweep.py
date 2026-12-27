"""Everything a hand reaches on the page within a few presses, looked at in every width, language and look: `python -m underlight.cards.tour.sweep [--share 1/6] [--shots folder]`.

Nobody lists the views. The sweep presses what it finds, goes on from every view that offers something new, and asks of each the same few questions: `look.js`.
What was wrong when the sweep came is written down in known.json by kind and place; a place may leave that list and none may join it."""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Lock, local
from typing import Any
from zlib import crc32

from underlight.cards.tour.browser import Browser, PageFailed

HERE = Path(__file__).resolve().parent
LOOK = (HERE / "look.js").read_text(encoding="utf-8").removesuffix("look([])\n") + "return look(given[0])"
KNOWN = HERE / "known.json"
LACKS = re.compile(r"No module named '(torch|av|comfy|comfy_api|comfy_extras|comfy_execution|nodes|execution|kornia|safetensors|transformers|psutil)\b")
"""What only a real ComfyUI brings. A step that needs it cannot be judged here."""
FIRST = ((980, 1163),)
WIDTHS = ((390, 844), (844, 390), (760, 1000), (1180, 600), (1440, 900), (2560, 1300))
EDGES = """
const found = new Set(), rules = list => { for (const one of list) { for (const [, side, much] of (one.conditionText ?? '').matchAll(/\\((min|max)-width: ?(\\d+)px\\)/g)) found.add(Number(much) + (side === 'max' ? 1 : 0)); if (one.cssRules) rules(one.cssRules) } }
for (const sheet of [...document.styleSheets, ...deep(document, '*').flatMap(one => one.shadowRoot?.adoptedStyleSheets ?? [])]) try { rules(sheet.cssRules) } catch {}
return [...found].filter(one => one > 390 && one < 1600).sort((a, b) => a - b).reduce((kept, one) => one - (kept.at(-1) ?? 0) > 40 ? [...kept, one] : kept, [])
"""
"""The narrowest width at which each layout of the page is used: there it is the tightest."""
LANGUAGES = ("en", "zh-Hans", "ja", "ko", "zh-Hant")
USUAL = {"skin": "handmade", "theme": "underlight", "when": "night"}
LOOKS: tuple[dict[str, str], ...] = (USUAL, {**USUAL, "skin": "glass"}, {**USUAL, "theme": "graphite", "when": "day"}, {"skin": "glass", "theme": "vermilion", "when": "day"})
DEEP, ALIKE = 3, 2
"""How many presses one after the other, and how many of the presses that look alike in one view."""
LONG = "a snail that carries a house over a wet road at night while seventeen lanterns swing in the wind"
IDEAS = ("a lighthouse in fog", LONG)

CONTROLS = """
// A class that says how things stand, such as what gave way to a long word, is no part of a name: in another language it is not there.
const own = [...document.querySelectorAll('dialog[open], [popover]:popover-open')].at(-1) ?? document
const name = one => one.tagName.toLowerCase() + (one.id ? '#' + one.id : '') + [...one.classList].filter(name => !/^(is|on|open|now|lit)$|^(is|has|gives)-|\\d/.test(name)).slice(0, 3).map(name => '.' + name).join('')
const place = one => { const way = []; for (let at = one; at && at !== document.body && way.length < 3; at = at.parentElement ?? at.getRootNode().host) if (at.id || at.classList.length || at === one) way.unshift(name(at)); return way.join(' ') }
const count = {}
const found = deep(own, 'button, a[href^="/"], a[href^="#"], summary, [role=button], input[type=checkbox], input[type=radio]').filter(one => (seen(one) || one.labels?.[0] && seen(one.labels[0])) && !one.disabled && !one.closest('[inert]')).map(one => {
  const where = place(one); count[where] = (count[where] ?? 0) + 1
  return { one, where, nth: count[where] - 1, says: (one.getAttribute('aria-label') || one.innerText || one.labels?.[0]?.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 40) }
})
"""
STILL = """
const mark = () => deep(document, '*').length + ' ' + [...document.querySelectorAll('img')].filter(one => !one.complete).length + document.title
for (const one of document.getAnimations()) if (one.effect?.getComputedTiming().endTime !== Infinity) try { one.finish() } catch {}
// Words that lie by a measure are laid again when a frame is drawn, and without a graphics card that can take longer than any wait.
const frame = () => new Promise(done => { requestAnimationFrame(() => requestAnimationFrame(done)); setTimeout(done, 2000) })
let was = mark(), same = 0
for (let n = 0; n < 60 && same < 3; n++) { await new Promise(done => setTimeout(done, 60)); const now = mark(); same = now === was ? same + 1 : 0; was = now }
await document.fonts.ready
await frame()
"""


def settle(browser: Browser) -> None:
    """The page stands still and waits for nothing. What a press opens is often fetched first, and on a busy computer the page is quiet meanwhile."""
    for _ in range(8):
        browser.arrived()
        asked = browser.asked
        browser.js(STILL)
        if browser.asked == asked:
            return


class Stand:
    """The desk of one visit. It goes with everything that was pressed in it."""

    def __init__(self, laid: Path | None = None, base: Path | None = None) -> None:
        self.base = base or Path(tempfile.mkdtemp(prefix="underlight-sweep-"))
        if laid:
            for name in ("output", "user", "input"):
                shutil.copytree(laid / name, self.base / name, dirs_exist_ok=True)
        self.told, self.lines = 0, local()
        self.said = (self.base / "log.txt").open("wb")
        self.program = subprocess.Popen([sys.executable, "-B", str(HERE / "stand.py"), str(self.base)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.said, encoding="utf-8")
        assert self.program.stdout
        self.address = self.program.stdout.readline().strip()
        if not self.address:
            raise RuntimeError((self.base / "log.txt").read_text(encoding="utf-8")[-3000:])

    def do(self, name: str, /, _language: str = "en", _door: str = "page", **given: Any) -> dict[str, Any]:
        told: dict[str, Any] = self.ask(f"/underlight/do/{name}?language={_language}", json.dumps(given).encode(), {"X-Underlight": "1", "X-Underlight-Door": _door, "Content-Type": "application/json"})
        return told

    def ask(self, path: str, body: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
        """One line for all questions of a thread: Windows has no more than sixteen thousand of them in two minutes."""
        if hasattr(self.lines, "one"):
            with contextlib.suppress(ConnectionError, HTTPException):  # The other end lays down after a minute of silence.
                return self._ask(path, body, headers)
        self.lines.one = HTTPConnection(self.address.removeprefix("http://"), timeout=60)
        return self._ask(path, body, headers)

    def _ask(self, path: str, body: bytes | None, headers: dict[str, str] | None) -> Any:
        self.lines.one.request("GET" if body is None else "POST", path, body, headers or {})
        answer = self.lines.one.getresponse()
        said = answer.read()
        if answer.status >= 400:
            raise RuntimeError(f"{path}: {answer.status} {said[:300]!r}")
        return json.loads(said or b"null")

    def touched(self) -> bool:
        return bool(self.ask("/stand/touched"))

    def hold(self, gate: str) -> None:
        self.ask(f"/stand/{gate}", b"")

    def lay(self) -> None:
        """What a desk holds after a week: a row of pictures, a change, a wall, one that failed."""
        for idea in IDEAS:
            made = self.do("draw", idea=idea)["result"]
            self.done(made["sheet"])

    def done(self, sheet: str) -> None:
        end = time.monotonic() + 60
        while any(one["state"] in ("waiting", "drawing") for paper in self.do("list_sheets")["result"]["sheets"] if paper["id"] == sheet for one in paper["versions"]):
            if time.monotonic() > end:
                raise RuntimeError(f"{sheet} is not drawn")
            time.sleep(0.05)

    def faults(self, fresh: bool = False) -> list[str]:
        """What ended in a Python error on the way, or with `fresh` since the last look."""
        every = self._faults()
        new, self.told = every[self.told if fresh else 0:], len(every)
        return new

    def _faults(self) -> list[str]:
        lines, found, way = (self.base / "log.txt").read_text(encoding="utf-8", errors="replace").splitlines(), [], []
        for before, line in zip(["", *lines], lines):
            if line.startswith("Traceback"):
                way = []
            elif own := re.match(r'\s+File ".*?/underlight/(?!cards/tour/)(.*?)", line (\d+), in (.*)', line.replace("\\", "/")):
                way.append(f"{own[1]}:{own[2]} {own[3]}")
            elif before.startswith("  ") and re.match(r"[\w.]*(?:Error|Exception|Interrupt|Timeout)\b", line) and not LACKS.search(line) and "from here" not in line and "nothing is" not in line and "no program" not in line and (way or not line.startswith("ConnectionResetError")):  # the browser went on to the next view
                found.append(f"{line[:200]} at {' < '.join(way[:-5:-1])}")
        return found

    def close(self) -> None:
        assert self.program.stdin and self.program.stdout
        self.program.stdin.close()
        try:
            self.program.wait(10)
        except subprocess.TimeoutExpired:
            self.program.kill()
            self.program.wait(10)
        self.program.stdout.close()
        self.said.close()
        shutil.rmtree(self.base, ignore_errors=True)


@dataclass(frozen=True)
class Press:
    where: str
    nth: int
    says: str


@dataclass
class View:
    start: str
    way: tuple[Press, ...]
    number: int = 0
    wrong: list[tuple[str, str, str]] = field(default_factory=list)
    offers: list[Press] = field(default_factory=list)
    broken: str = ""

    def turn(self) -> int:
        """The same for this view in every run, whatever was found before it: which language, which skin and which share it belongs to."""
        return crc32(" ".join([self.start, *(f"{one.where} {one.nth}" for one in self.way)]).encode())

    def __str__(self) -> str:
        return " > ".join([self.start, *(one.says or one.where for one in self.way)])


STARTS = {
    "the desk": "/underlight/", "on its way": "/underlight/", "refused": "/underlight/", "one picture": "/underlight/#{sheet}", "the training": "/underlight/training/",
    "nothing here yet": "/underlight/", "upright and flat": "/underlight/", "one upright": "/underlight/#{sheet}", "a question": "/underlight/", "pictures to learn from": "/underlight/training/",
}


def held(gate: str) -> Callable[[Stand], None]:
    def scene(stand: Stand) -> None:
        stand.hold(gate)
        stand.do("draw", idea=LONG)
    return scene


def odd_shapes(stand: Stand) -> None:
    for wide, high in ((1536, 640), (832, 1216)):
        stand.done(stand.do("draw", idea=LONG, settings={"width": wide, "height": high})["result"]["sheet"])


def one_upright(stand: Stand) -> None:
    sheet = stand.do("list_sheets")["result"]["sheets"][0]["id"]
    for _ in range(3):
        stand.do("draw", idea=LONG, sheet=sheet, settings={"width": 832, "height": 1216})
        stand.done(sheet)


def to_learn_from(stand: Stand) -> None:
    batch = stand.base / "user" / "underlight" / "training" / "incoming" / "ab12"
    batch.mkdir(parents=True, exist_ok=True)
    for picture in [*(stand.base / "output").rglob("*.png")][:8]:
        shutil.copy2(picture, batch / picture.name)
    task = stand.do("train_dropped", batch="ab12", name="Dots")["result"]["task"]
    stand.do("wait", _door="shell", id=task)


SCENES: dict[str, Callable[[Stand], Any]] = {
    "on its way": held("hold"), "refused": held("refuse"), "nothing here yet": lambda stand: stand.hold("bare"), "upright and flat": odd_shapes, "one upright": one_upright, "pictures to learn from": to_learn_from,
}
"""What happened before the page opened."""


def ask(stand: Stand) -> None:
    papers = stand.do("list_sheets")["result"]["sheets"]
    stand.do("ask_person", _door="chat", question="Which one shall go on the wall beside the window in the kitchen?", choices=[{"words": "The upright one with the lanterns", "sheet": papers[0]["id"]}, {"words": "The other"}])


THEN: dict[str, Callable[[Stand], Any]] = {"a question": ask}
"""What happens once the page is open."""


REFUSED = """
const plain = window.fetch
window.refused = []
window.fetch = async (...asked) => {
  const answer = await plain(...asked), name = String(asked[0]).match(/\\/underlight\\/do\\/(\\w+)/)?.[1]
  if (name) answer.clone().json().then(({ ok, trouble }) => { if (!ok) window.refused.push([name, trouble?.code ?? '', trouble?.say ?? '', ...(trouble?.repairs ?? []).filter(one => one.do === 'get_ready').map(one => one.say)]) }, () => {})
  return answer
}
"""
UNTOLD = """
const plain = words => words.replace(/\\s+/g, ''), loud = window.refused.splice(0).filter(([name, code]) => !given[0].includes(name) && !given[0].includes(code))
let quiet = loud
for (let n = 0; quiet.length && n < 30; n++) {
  if (n) await new Promise(done => setTimeout(done, 100))
  const all = plain([document.body, ...deep(document, '*').map(one => one.shadowRoot).filter(Boolean)].map(one => one.textContent).join(' '))
  // One that follows from another takes its place on the page.
  quiet = loud.slice(loud.findLastIndex(([, , ...says]) => says.some(say => say && all.includes(plain(say)))) + 1)
}
return quiet.map(([name, , say]) => [name, say])
"""
"""What the desk refused and the page says nowhere: something stays empty, and nobody learns why."""

OTHERWISE = ["what_is_missing", "still_in_use"]
"""The first is asked before anybody wants the model, and whoever then fetches it is told. For the second the gallery has words of its own."""


class Sweep:
    def __init__(self, share: tuple[int, int] = (1, 1), hands: int = 4, shots: Path | None = None, starts: dict[str, str] | None = None, whole: bool = False) -> None:
        self.share, self.hands, self.shots, self.starts, self.whole = share, hands, shots, starts or STARTS, whole
        self.first = Stand()
        self.first.lay()
        self.sheet = self.first.do("list_sheets")["result"]["sheets"][0]["id"]
        self.ready: deque[Future[Stand]] = deque()
        self.makers = ThreadPoolExecutor(hands)
        self.clean: list[Stand] = []
        """Where nobody has written anything yet, so that the next visit finds what the first one found."""
        self.own = local()
        self.browsers: list[Browser] = []
        self.lock = Lock()

    def stand(self) -> Stand:
        with self.lock:
            if self.clean:
                return self.clean.pop()
            self.ready.append(self.makers.submit(Stand, self.first.base))
            next_one = self.ready.popleft() if len(self.ready) > self.hands else self.makers.submit(Stand, self.first.base)
        return next_one.result()

    def browser(self) -> Browser:
        if not hasattr(self.own, "browser"):
            self.own.browser = Browser()
            self.own.browser.ask("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
            self.own.browser.ask("Browser.grantPermissions", permissions=["clipboardReadWrite", "clipboardSanitizedWrite"])
            self.own.browser.ask("Page.addScriptToEvaluateOnNewDocument", source=REFUSED)
            self.browsers.append(self.own.browser)
        return self.own.browser

    def go(self, browser: Browser, stand: Stand, view: View, language: str) -> bool:
        path, _, sheet = self.starts[view.start].format(sheet=self.sheet).partition("#")
        browser.open(f"{stand.address}{path}?language={language}" + (f"#{sheet}" if sheet else ""))
        browser.until("return document.body && !document.body.classList.contains('opening') && document.body.innerText.trim().length > 40", what="the page")
        if view.start in THEN:
            THEN[view.start](stand)
            time.sleep(0.4)
        settle(browser)
        self.own.untold = browser.js(UNTOLD, OTHERWISE)
        for press in view.way:
            with contextlib.suppress(PageFailed):  # On a busy computer an answer takes a moment.
                browser.until(CONTROLS + "return found.some(one => one.where === given[0] && one.nth === given[1])", press.where, press.nth, seconds=4)
            if not browser.js(CONTROLS + "const it = found.find(one => one.where === given[0] && one.nth === given[1]); if (!it) return false; it.one.scrollIntoView({ block: 'nearest' }); it.one.focus?.(); it.one.click(); return true", press.where, press.nth):
                return False
            settle(browser)
            self.own.untold += browser.js(UNTOLD, OTHERWISE)
        return True

    def visit(self, view: View, language: str, look: dict[str, str], widths: tuple[tuple[int, int], ...]) -> View:
        browser, stand = self.browser(), Stand() if view.start == "nothing here yet" else self.stand()
        try:
            stand.do("choose", language=language, **look)
            stand.touched()
            if view.start in SCENES:
                SCENES[view.start](stand)
            browser.ask("Emulation.setDeviceMetricsOverride", width=980, height=1163, deviceScaleFactor=1, mobile=False)
            if not self.go(browser, stand, view, language):
                view.broken = "the way there is gone"
                return view
            view.offers = [Press(**one) for one in browser.js(CONTROLS + "return found.map(({ where, nth, says }) => ({ where, nth, says }))")]
            if len(widths) > 1:
                widths = (*widths, *((wide, (700, 900, 1100)[at % 3]) for at, wide in enumerate(browser.js(EDGES), 0 if self.whole else view.turn())))
            for wide, high in widths:
                browser.ask("Emulation.setDeviceMetricsOverride", width=wide, height=high, deviceScaleFactor=1, mobile=False)
                settle(browser)
                for kind, where, words in browser.js(LOOK, IDEAS):
                    view.wrong.append((kind, where, f"{words} [{wide} {language}{'' if look == USUAL else ' ' + '/'.join(look.values())}]"))
                if self.shots:
                    browser.shot(self.shots / f"{view.number:03}-{language}-{wide}.png")
            view.wrong += [("server", said, str(view)) for said in stand.faults()]
            view.wrong += [("untold", name, f"{say} [{view}]") for name, say in self.own.untold]
            view.wrong += [("script", said.split("\n")[0][:160], str(view)) for said in browser.said]
        except (PageFailed, TimeoutError) as error:
            view.broken = f"{type(error).__name__}: {error}"
        finally:
            if view.start in {*SCENES, *THEN} or view.broken or stand.faults() or stand.touched():
                self.makers.submit(stand.close)
            else:
                self.clean.append(stand)
        return view

    def mine(self, view: View) -> bool:
        return view.turn() % self.share[1] == self.share[0] - 1

    def run(self) -> list[View]:
        """In widening circles: what one view offers for the first time is pressed in the next. The shares part at the first press, and each goes on from its own."""
        met: set[tuple[str, str]] = set()
        every: list[View] = []
        ring = [View(start, ()) for start in self.starts]
        with ThreadPoolExecutor(self.hands) as pool:
            for deep in range(DEEP + 1):
                for view in ring:
                    view.number = len(every)
                    every.append(view)
                seen = [*pool.map(lambda view: self.visit(view, "en", USUAL, FIRST), ring)]
                ring = []
                for view in seen if deep < DEEP else ():
                    alike: dict[str, int] = {}
                    for press in view.offers:
                        alike[press.where] = alike.get(press.where, 0) + 1
                        if alike[press.where] <= ALIKE and (press.where, press.says) not in met:
                            met.add((press.where, press.says))
                            ring.append(View(view.start, (*view.way, press)))
                if deep == 0:
                    ring = [view for view in ring if self.mine(view)]
            mine = [view for view in every if not view.broken and (view.way or self.mine(view))]

            def again(view: View) -> View:
                turn = view.turn() // self.share[1]
                for language, one in [(LANGUAGES[at], at) for at in range(5)] if self.whole else [(LANGUAGES[1 + turn % 4], turn // 4)]:
                    for look in (LOOKS[one % len(LOOKS)], USUAL):  # The glass skin shows some buttons only under a pointer.
                        other = View(view.start, view.way, view.number)
                        self.visit(other, language, look, WIDTHS)
                        if not other.broken:
                            break
                    view.wrong += other.wrong
                    view.broken = view.broken or other.broken and f"in {language}: {other.broken}"
                return view

            [*pool.map(again, mine)]
        return every

    def close(self) -> None:
        for browser in self.browsers:
            browser.close()
        for stand in self.clean:
            stand.close()
        while self.ready:
            self.ready.popleft().result().close()
        self.makers.shutdown()
        self.first.close()


def main() -> int:
    import argparse

    asked = argparse.ArgumentParser(prog="python -m underlight.cards.tour.sweep", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--share", default="1/1")
    asked.add_argument("--hands", type=int, default=min(4, os.cpu_count() or 1))
    asked.add_argument("--shots", type=Path, help="a folder for a picture of every view")
    asked.add_argument("--count", action="store_true", help="write known.json anew")
    asked.add_argument("--whole", action="store_true", help="every view in all five languages, not in one of them: a quarter of an hour on twelve cores")
    asked.add_argument("--start", action="append", choices=[*STARTS])
    given = asked.parse_args()
    mine, _, of = given.share.partition("/")
    with contextlib.closing(Sweep((int(mine), int(of)), given.hands, given.shots, {name: STARTS[name] for name in given.start} if given.start else None, given.whole)) as sweep:
        every = sweep.run()
    return told(every, None if given.start else given.count, int(of))


def lost(every: list[View], shares: int) -> bool:
    """A sweep that hardly gets anywhere has seen nothing, and that is no good news."""
    away = sum(bool(view.broken) for view in every)
    if len(every) < 220 // shares or away > len(every) / 4:
        print(f"the sweep did not get around: {away} of {len(every)} views were not reached")
        return True
    return False


def told(every: list[View], count: bool | None, shares: int) -> int:
    """Whether something is wrong that was not known. A place that is well again may leave the list, and says so."""
    found: dict[str, list[str]] = {}
    for view in every:
        for kind, where, words in view.wrong:
            found.setdefault(f"{kind} {where}", []).append(f"{words} in {view.number:03} {view}")
    if count:
        KNOWN.write_text(json.dumps(sorted(found), indent=1) + "\n", encoding="utf-8", newline="\n")
    known = {*json.loads(KNOWN.read_text(encoding="utf-8"))} if KNOWN.is_file() else set()
    new = sorted({*found} - known)
    for key in new:
        print(f"{key}  ({len(found[key])})\n    {found[key][0]}")
    if count is not None and (well := known - {*found}):
        print("no longer seen, and may leave known.json: " + ", ".join(sorted(well)))
    for view in every:
        if view.broken:
            print(f"BROKEN {view}: {view.broken}")
    print(f"{len(every)} views, {sum(bool(view.broken) for view in every)} not reached, {len(new)} new faults, {len(found) - len(new)} known")
    return 1 if new or lost(every, shares) else 0
