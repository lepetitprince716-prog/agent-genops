"""The page door: a hand that opens the envelope, takes the card, does what the card asks for and presses its button."""
from __future__ import annotations

import math
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from ...hub import jobs, operations
from .browser import Browser, PageFailed
from .desk import Desk, Failed
from .given import Given, filled

_READY = "return !!document.body && !document.body.classList.contains('opening') && !!document.querySelector('.bag')"
_STAGE = "return deep(document, '#put-away').some(seen)"
_SAYS = "return deep(document, '.trouble, [role=alert]').filter(seen).map(one => one.innerText.trim()).filter(Boolean).join(' ')"
_HAND = Path(__file__).with_name("hand.js").read_text(encoding="utf-8") + "return rules(given[0])"
_A_HAND = 0.6
"""Nobody types sooner after a press, and the table is still being laid."""
_STEPS = ("draw", "make", "take_answer", "save_as")


class PageDoor:
    def __init__(self, desk: Desk, browser: Browser) -> None:
        self.desk, self.browser = desk, browser

    def visit(self, card: dict[str, Any], gets: Given, known: dict[str, str], name: str, draws: bool = False) -> dict[str, Any]:
        """Everything up to the button, on a sheet of its own that begins like the one the chat draws on. Returns what the button sent. With `draws` it goes through and the drawn version comes back too."""
        sent: list[tuple[str, dict[str, Any]]] = []
        sheet = self.desk.twin(known["sheet"]) if "sheet" in known else ""

        stood = self.desk.standing()
        begun = {version["id"] for version in self.desk.sheet(sheet)["versions"]} if sheet else set()

        def held(step: str) -> Any:
            if draws and step != "save_as":  # a file would go to where the person last saved one
                return lambda body: sent.append((step, body))
            return lambda body: sent.append((step, body)) or {"ok": False, "trouble": {"code": "held", "say": "", "facts": {}, "repairs": []}}

        self.browser.answers(**{step: held(step) for step in _STEPS})
        at = "the desk"
        try:
            self.browser.open(f"{self.desk.comfy.url}/underlight/?language=en{'#' + sheet if sheet else ''}")
            self.browser.until(_READY, seconds=30, what="the desk")
            if self.browser.js(_STAGE):  # the desk begins where it was left, and a stage covers the envelopes
                self.browser.press("#put-away")
            at = "the envelope"
            self.browser.press(f".bag.{card['envelope']} .opener")
            at = "the card"
            self.browser.press(f"#spread [data-card={card['id']}]")
            time.sleep(_A_HAND)
            words = gets.make.get("prompt") or gets.make.get("idea", "")
            for number, step in enumerate(gets.page):
                at = " ".join(map(str, step[:2]))
                if number == len(gets.page) - 1:
                    self.browser.place(step[1], seconds=40)
                    self.browser.shot(self.desk.out / "pictures" / f"{name}-page.png")
                    touched = [step[0] for step in gets.page[:-1] if step[0] != "press"]
                    if wrong := self.browser.js(_HAND, {"card": card["id"], "words": words if "type" in touched else "", "touched": len(gets.page) > 1}):
                        raise PageFailed("not as in every other tool: " + "; ".join(wrong))
                self._do(step, {**known, "words": words})
            until = time.monotonic() + 5
            while not sent and time.monotonic() < until:
                time.sleep(0.05)
            if not sent:
                raise PageFailed("the button sent nothing")
            if draws and sent[0][0] != "save_as":
                sheet = sheet or self.browser.until("return location.hash.slice(1)", what="the sheet")
        except PageFailed as failed:
            self.browser.shot(self.desk.out / "pictures" / f"{name}-page.png")
            raise Failed({"code": "page_stopped", "say": f"The page stopped at {at}. {self.browser.js(_SAYS)}".strip(), "detail": "\n".join([str(failed), *self.browser.said])}) from None
        finally:
            self.browser.answers()
            # A stage makes a sheet of its own as soon as it is set up.
            for made in {self.browser.js("return location.hash.slice(1).split('/')[0]"), *(body.get("sheet", "") for _, body in sent)} - stood - {""}:
                self.desk.keep_apart(made)
        step, body = sent[0]
        found = {"step": step, "sent": body, "said": self.browser.said}
        if draws and step != "save_as":
            version = self.desk.comes(self.desk.keep_apart(sheet), begun)
            found |= {"first": version["seconds"], "pictures": self.desk.pieces(version, f"{name}-page-drawn")}
        return found

    def _do(self, step: list[Any], known: dict[str, str]) -> None:
        kind, selector, *more = step
        selector = filled(selector, known)
        if kind == "press":
            self.browser.press(selector, seconds=40)
        elif kind == "type":
            self.browser.type(selector, known["words"])
        else:
            across, down, wide, high, *_ = self.browser.place(selector, seconds=40)
            left, top = across - wide / 2, down - high / 2
            if kind == "circle":
                x0, y0, x1, y1 = more[0]
                middle, reach = ((x0 + x1) / 2, (y0 + y1) / 2), ((x1 - x0) / 2, (y1 - y0) / 2)
                self.browser.drag([[left + wide * (middle[0] + reach[0] * math.cos(turn / 12 * math.pi)), top + high * (middle[1] + reach[1] * math.sin(turn / 12 * math.pi))] for turn in range(25)])
            else:
                self.browser.drag([[across, down], [across + 0.5 * more[0][0], down + 0.5 * more[0][1]], [across + more[0][0], down + more[0][1]]])


def would_run(desk: Desk, sent: dict[str, Any], order: dict[str, Any], sheet: str) -> dict[str, Any]:
    """The job this order from the page makes, up to the queue. A hand is not as exact as numbers, and a tool may look at the picture and begin with another model: where both speak of the same thing the chat's order counts."""
    twin = desk.twin(sheet) if sheet else ""
    given = {**sent, "model": order.get("model", ""), "settings": {**sent.get("settings", {}), **order.get("settings", {})}, **({"sheet": twin} if twin else {})}
    held: dict[str, Any] = {}
    real = jobs.start
    jobs.start = lambda call, graph, sheet, version, *_, **__: held.update(graph=graph, sheet=desk.keep_apart(sheet), version=version)
    try:
        answer = operations.run("draw", given, replace(desk.call, door="page"))
    finally:
        jobs.start = real
    if not answer["ok"]:
        raise Failed({**answer["trouble"], "step": "draw", "given": given})
    return held
