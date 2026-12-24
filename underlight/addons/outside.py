"""What an add-on for a service outside is made of: a card whose picture comes from somewhere else, and a place for what it keeps."""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ..cards import shelf
from ..hub import Answer, Call, Next, Trouble, jobs, places, settings, sheets, turned

FOLDER = "addons"


@dataclass(frozen=True)
class OutsideChoice(shelf.Choice):
    """One model of the service. `tested` are the values it starts from, `offers` every value of a dial that is a choice."""

    tested: Mapping[str, Any] = field(default_factory=dict)
    offers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    how: str = ""

    @property
    def advice(self) -> str:
        return self.how


@dataclass(frozen=True)
class OutsideCard(shelf.Card):
    """It has no graph, so nothing that draws by itself can use it: several at once, letting go of a ruler, the editor.
    `make` and the page only lay out what is wanted. The next step is always the person's."""

    addon: str = ""

    @property
    def page(self) -> str:
        return f"/underlight/addon/{self.addon}/page.js"

    def _file(self, choice: shelf.Choice) -> dict[str, Any]:
        raise Trouble("only_by_hand", card={"text": f"card.{self.id}.name"})

    def tested(self, choice: shelf.Choice) -> dict[str, Any]:
        return dict(choice.tested)

    def known(self, call: Call, choice: shelf.Choice) -> dict[str, list[str]]:
        return {name: [*offered] for name, offered in choice.offers.items()}

    def lay_out(self, call: Call, paper: sheets.Sheet | None, choice: shelf.Choice, wanted: dict[str, Any]) -> Answer:
        wanted = self.finished(call, choice, wanted)
        paper = paper or sheets.new(call, wanted["idea"] or settings.to_person(call).say(f"card.{self.id}.name"))
        return self.asks(call, paper, _laid(call, paper, wanted))

    def finished(self, call: Call, choice: shelf.Choice, wanted: dict[str, Any]) -> dict[str, Any]:
        """The last word on what the version holds."""
        return wanted

    def asks(self, call: Call, paper: sheets.Sheet, version: sheets.Version) -> Answer:
        """What `make` answers. For an AI: what the person does now."""
        return Answer({"sheet": paper.id, "version": version.id, "state": version.state}, Next("wait", {"id": paper.id}, call.say(f"card.{self.id}.asks")))


def _laid(call: Call, paper: sheets.Sheet, wanted: dict[str, Any]) -> sheets.Version:
    """One that still waits for the person is changed where it lies, or a talk with an AI would pile them up."""
    top = paper.version() if paper.now else None
    if top is None or top.state != "yours" or top.card != wanted["card"]:
        return sheets.add(call, paper.id, state="yours", **wanted)
    fields = {name: value for name, value in wanted.items() if name not in ("begun_with", "source")}
    left = turned.left(top.turned, replace(top, **fields), wanted["begun_with"]) if top.turned else {}
    return sheets.change(call, paper.id, top.id, **fields, turned=left, trouble=None)


def read_card(folder: Path) -> tuple[dict[str, Any], tuple[OutsideChoice, ...]]:
    """The fields of the card in an add-on's folder, for a class of its own to be made of."""
    data = json.loads((folder / "card.json").read_text(encoding="utf-8"))
    more = [{name: choice.pop(name) for name in ("tested", "offers")} for choice in data["choices"]]
    card = shelf.from_json(data, folder)
    how = [(folder / "writing" / f"{choice.writing}.md").read_text(encoding="utf-8") for choice in card.choices]
    choices = tuple(OutsideChoice(**{**vars(choice), "tested": its["tested"], "offers": {name: tuple(values) for name, values in its["offers"].items()}, "how": words}) for choice, its, words in zip(card.choices, more, how))
    return {**vars(card), "choices": choices, "addon": folder.name}, choices


def place(call: Call, addon: str) -> Path:
    """The folder in which an add-on keeps what is its own."""
    return call.places.data / FOLDER / addon


def keeps(call: Call, addon: str) -> bool:
    return any(place(call, addon).glob("*"))


def forget(call: Call, addon: str) -> None:
    for path in place(call, addon).glob("*"):
        places.patiently(path.unlink)


def bring_in(call: Call, paper: sheets.Sheet, version: sheets.Version, picture: Any, **known: Any) -> sheets.Version:
    """A picture the person brought from the service becomes that of a version."""
    from ..circle import pixels

    name = f"underlight/{paper.id}-{version.id}.png"
    target = call.places.output / name
    target.parent.mkdir(parents=True, exist_ok=True)
    pixels.write(target, picture)
    return sheets.change(call, paper.id, version.id, state="done", trouble=None, **jobs.standing(call, (sheets.Piece(name),)), **known)
