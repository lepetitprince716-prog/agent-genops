"""The page in a real browser, worked by keys alone. What the server would answer lies there as files."""
import base64
import io
import json
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import pretend
from underlight.hub import operations, places, sheets, texts
from underlight.hub.call import Call
from underlight.hub.places import ForNow
from underlight.poster import BrowserNotFound, browser, find_browser
from underlight.poster.test_poster import hold_a_browser

PACK = Path(__file__).resolve().parents[1]
KEYS = {"Backspace": 8, "Tab": 9, "Enter": 13, "Escape": 27, " ": 32, "PageUp": 33, "PageDown": 34, "End": 35, "Home": 36, "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Delete": 46}
WRITES = {"Enter": "\r", " ": " "}
# The page listens to ComfyUI all the time. Nobody speaks here.
SILENT = "<script>WebSocket = class { constructor() { setTimeout(() => this.onopen?.()) } }</script>"
EYES = """
  window.up = one => one.assignedSlot ?? one.parentElement ?? one.getRootNode().host ?? null
  window.all = (css, root = document) => [...root.querySelectorAll('*')].flatMap(one => [...one.matches(css) ? [one] : [], ...one.shadowRoot ? all(css, one.shadowRoot) : []])
  window.held = () => { let one = document.activeElement; while (one?.shadowRoot?.activeElement) one = one.shadowRoot.activeElement; return one === document.body ? null : one }
  window.words = one => (one.getAttribute('aria-label') || (one.labels?.length ? one.labels[0].textContent : one.textContent) || one.placeholder || '').trim()
  window.tell = one => { if (!one) return null; const { left, top, width, height } = one.getBoundingClientRect(); return { name: words(one), tag: one.localName, id: one.id, kind: one.className?.toString() ?? '', box: [left, top, width, height] } }
  window.until = async done => { for (let n = 0; n < 400; n++) { const found = done(); if (found) return found; await new Promise(next => setTimeout(next, 20)) } throw new Error(`never: ${done}`) }
"""


class ByKeys(unittest.TestCase):
    """What the tests of every tool have in their hands."""

    @classmethod
    def setUpClass(cls):
        try:
            find_browser()
        except BrowserNotFound:
            raise unittest.SkipTest("no Edge or Chrome on this computer") from None
        holder = ForNow(prefix="keys ")
        cls.addClassCleanup(holder.cleanup)
        cls.addClassCleanup(browser.finish_clearing, 30)
        hold_a_browser(cls, Path(holder.name))
        parts = {f"underlight/{to}/{path.relative_to(folder).as_posix()}": path for to, folder in {"page": PACK / "desk" / "page", "fonts": PACK / "fonts"}.items() for path in folder.rglob("*.*") if path.suffix in (".js", ".css", ".svg", ".webp", ".woff2")}
        cls.parts = {name: path for name, path in parts.items() if "/." not in name}

    def setUp(self):
        folder = ForNow(prefix="table ")
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.call = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())
        self.call.places.output.mkdir()
        for name in ("underlight.cards.drawing.missing", "underlight.models.choosing.missing"):
            here = mock.patch(name, return_value=[], create=True)
            here.start()
            self.addCleanup(here.stop)

    def lay(self, card="text_to_picture", size=(1216, 832), sheet="", **given):
        """A finished picture. Its sheet and version come back."""
        name = f"{card or 'own'}-{len(list(self.call.places.output.iterdir()))}.png"
        Image.linear_gradient("L").resize(size).convert("RGB").save(self.call.places.output / name)
        sheet = sheet or sheets.new(self.call, "a fox").id
        told = {"card": card, "choice": "", "state": "done", "picture": name, "pieces": (sheets.Piece(name),), "width": size[0], "height": size[1], "idea": "a fox", **given}
        return sheet, sheets.add(self.call, sheet, **told).id

    @contextmanager
    def page(self, html: str, *, width=1280, height=860, language="en", answers=None, reduced=False, forced=False) -> Iterator[browser.Page]:
        """`answers` are what the operations of the desk say, by their names, and other files by their addresses."""
        call = Call(language, "page", self.call.places, self.call.comfy)
        said = {f"underlight/do/{name}": {"ok": True, "result": answer} for name, answer in (answers or {}).items() if not isinstance(answer, (bytes, Path))}
        said |= {"underlight/operations": [{"name": one.name} for one in operations.offered("page")], **{f"underlight/texts/{one}": {"language": one, "texts": texts.everything(one)} for one in {language, "en"}}}
        files = {**self.parts, **{name: json.dumps(answer).encode() for name, answer in said.items()}, **{name: answer for name, answer in (answers or {}).items() if isinstance(answer, (bytes, Path))}}
        for paper in sheets.recent(call):
            files |= {f"underlight/picture/{paper.id}/{version.id}": call.places.output / version.picture for version in paper.versions if version.picture}
        with browser.open_page(html, browser.Viewport(width, height, 1), assets=files, work_dir=None, browser=None, timeout=120) as page:
            page.call("Emulation.setFocusEmulationEnabled", enabled=True)
            page.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce" if reduced else "no-preference"}, {"name": "forced-colors", "value": "active" if forced else "none"}])
            page.evaluate(EYES)
            yield page

    @contextmanager
    def table(self, sheet="", *, card="", language="en", answers=None, **given) -> Iterator[browser.Page]:
        """The whole page with this sheet on the table."""
        answer = operations.run("open_page", {"sheet": sheet, "language": language}, self.call)
        self.assertTrue(answer["ok"], answer)
        quiet = {"list_requests": {"requests": []}, "list_people": {"people": []}, "recognise": {}}
        html = (PACK / "desk" / "page" / "index.html").read_text(encoding="utf-8").replace("<head>", f"<head>{SILENT}<script>history.replaceState(null, '', '?language={language}{f'&card={card}' if card else ''}#{sheet}')</script>")
        with self.page(html, language=language, answers={**quiet, "open_page": answer["result"], **(answers or {})}, **given) as page:
            page.evaluate("until(() => !document.body.classList.contains('opening') && document.querySelector('.bag')).then(() => document.fonts.ready).then(() => new Promise(done => setTimeout(done, 300)))")
            yield page

    def press(self, page, *keys, shift=False):
        for key in keys:
            code = KEYS.get(key) or ord(key.upper())
            given = {"key": key, "code": key if len(key) > 1 else "Space" if key == " " else f"Key{key.upper()}", "windowsVirtualKeyCode": code, "modifiers": 8 if shift else 0}
            words = WRITES.get(key) or (key if len(key) == 1 else "")
            page.call("Input.dispatchKeyEvent", type="keyDown", **given, **({"text": words} if words else {}))
            page.call("Input.dispatchKeyEvent", type="keyUp", **given)
        page.evaluate("new Promise(done => setTimeout(done, 80))")

    def held(self, page):
        """What has the focus: its name, tag, id, class and box."""
        return page.evaluate("tell(held())")

    def seen(self, page):
        """The window as it looks now."""
        return np.asarray(Image.open(io.BytesIO(base64.b64decode(page.call("Page.captureScreenshot", format="png", optimizeForSpeed=True)["data"]))).convert("RGB"), np.int16)

    def walk(self, page, most, key="Tab"):
        """Every stop of the key, as `held` tells it, and how much of the window round it looks different once the focus is there."""
        stops, before = [], self.seen(page)
        for _ in range(most):
            self.press(page, key)
            stop, now = self.held(page), self.seen(page)
            if not stop:
                break
            left, top, width, height = map(int, stop["box"])
            part = np.s_[max(0, top - 14):top + height + 14, max(0, left - 14):left + width + 14]
            stops.append({**stop, "changed": int((np.abs(now[part] - before[part]).sum(2) > 48).sum())})
            before = now
        return stops


class Table(ByKeys):
    def test_one_always_sees_where_the_focus_is(self):
        sheet, _ = self.lay()
        with self.table(sheet) as page:
            stops = self.walk(page, 24)
        self.assertEqual(len(stops), 24)
        self.assertEqual([stop["name"] for stop in stops if stop["changed"] < 40], [])


if __name__ == "__main__":
    unittest.main()
