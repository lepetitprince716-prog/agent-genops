"""The chat door: the steps an AI would take, over the protocol its program speaks."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from ...hub import settings, talking
from .desk import Desk, Failed
from .given import CARDS, Given, filled, over

_LONGEST = 3600


@dataclass(frozen=True)
class Drawn:
    """What came of one order. `order` is the call itself, so that anybody can send it again."""

    sheet: str
    version: dict[str, Any]
    order: dict[str, Any]
    seconds: float
    card_gb: float
    file: str = ""


class ChatDoor:
    def __init__(self, desk: Desk) -> None:
        self.desk, self.chat = desk, talking.Chat(name="tour")
        self._tools = {tool["name"] for tool in self.chat.ask("tools/list")["tools"]}

    def do(self, step: str, **given: Any) -> str:
        """One step as an AI calls it. What the list of tools does not name goes through `do_more`."""
        self.desk.heed()
        answer = self.chat.call(step, **given) if step in self._tools else self.chat.call("do_more", what=step, **{"with": given})
        said = answer["content"][0]["text"]
        if answer.get("isError"):
            raise Failed({**talking.trouble(said), "step": step, "given": given})
        if sheet := talking.facts(said).get("sheet"):
            self.desk.keep_apart(sheet)
        return said

    def prepare(self, given: Given) -> tuple[str, dict[str, Any], dict[str, str]]:
        """Lay down what the card works on. Returns the sheet, and what the last step said the order has to hold."""
        known, following_order = {"folder": str(self.desk.out / "pictures")}, {}
        for name, picture in zip(("sheet", "second"), given.brings):
            known[name] = talking.facts(self.do(given.bring if name == "sheet" else "bring_picture", file=str(CARDS / picture)))["sheet"]
        for step, asked in given.first:
            said = self.do(step, **filled(asked, known))
            known["sheet"] = talking.facts(said)["sheet"]
            if step == "make":
                self.wait(known["sheet"])
            else:
                following_order = talking.following(said)[1]
        return known.get("sheet", ""), following_order, known

    def order(self, card: dict[str, Any], choice: str, given: Given, sheet: str, begun: dict[str, Any], known: dict[str, str]) -> dict[str, Any]:
        named = {"card": card["opens"] if card.get("opens") else card["id"], **({"model": choice} if choice else {}), **({"sheet": sheet} if sheet else {})}
        return over(over(begun, named), filled(given.make, known))

    def draw(self, order: dict[str, Any]) -> Drawn:
        self.desk.most()
        said = self.do("make", **order)
        told = talking.facts(said)
        if "version" not in told:
            raise Failed({"code": "not_drawn", "say": said, "step": "make", "given": order})
        version = self.wait(told["sheet"], told["version"])
        return Drawn(told["sheet"], version, order, version["seconds"], self.desk.most())

    def save(self, given: Given, known: dict[str, str]) -> Drawn:
        """A card that draws nothing writes a file. The folder and the place of the last saving are the person's, so they come back."""
        step, asked = given.do[0], filled(given.do[1], known)
        before = settings.read(self.desk.call).get("saving", {})
        began = time.monotonic()
        try:
            said = talking.facts(self.do(step, **asked))
            if "file" not in said:  # what is cut for its place is shown first, and saved once somebody has seen it
                said = talking.facts(self.do(step, **asked, cut_is_right=True))
            file = said["file"]
        finally:
            settings.change(self.desk.call, "saving", **{name: before.get(name, "") for name in ("folder", "place")})
        return Drawn(known["sheet"], self._version(known["sheet"]), {"do": step, **asked}, round(time.monotonic() - began, 1), 0, file)

    def wait(self, sheet: str, version: str = "") -> dict[str, Any]:
        until = time.monotonic() + _LONGEST
        while (its := self._version(sheet, version))["state"] in ("waiting", "drawing") and time.monotonic() < until:
            try:
                self.do("wait", id=sheet)
            except Failed:  # the sheet holds the trouble in full
                time.sleep(0.2)
        if its["state"] != "done":
            raise Failed({**(its["trouble"] or {"code": its["state"], "say": its["state"]}), "sheet": sheet, "version": its["id"]})
        return its

    def _version(self, sheet: str, version: str = "") -> dict[str, Any]:
        paper = self.desk.sheet(sheet)
        return next(one for one in paper["versions"] if one["id"] == (version or paper["now"]))

    def close(self) -> None:
        self.chat.close()

